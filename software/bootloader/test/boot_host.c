/*
 * boot_host.c — 本物のブートローダの行の処理(App/boot_lines.c・boot_flash.c)を、PC の TCP の口で動かす(2026-11-30)
 *
 * PC の書き込みの道具 tools/fw.py を、そのまま(--port socket://localhost:<口>)つないで、書き込みを最後まで試すため。
 * test_fw.py が、これと fw.py を動かして、書けた中身を元のファイルと比べる。
 * Flash は fake_flash.c(0x08000000 に置いたメモリ)。
 *
 * 使い方: boot_host <口の番号> <書けた中身を書き出すファイル> [--app] [--quiet] [--drop-reply <文字>] [--drop-line <位置>]
 *   --app         はじめは走るプログラムが動いていることにする。fw begin を受けたら、走るプログラムと同じく
 *                 「#REBOOT bootloader」を返し、ブートローダに移って「#BOOT ready」を返す(App/sys/cmd.c と boot_main.c)
 *   --quiet       ブートローダが、つないだときに「#BOOT ready」を出さない(前に出したのは届いていない)
 *   --drop-reply  この文字で始まる返事を 1 回だけ送らない(無線で返事が消えたとき)
 *   --drop-line   この位置の fw の行を 1 回だけ受けなかったことにする(無線で行が欠けたとき)
 * 終わりのコード: 0 = fw end まで書けて、決まりやぶり(fake_flash.h)もない。1 = 決まりやぶりがある。2 = 書き終わる前に切れた
 */
#define _GNU_SOURCE  /* usleep を使うため */

#include <arpa/inet.h>
#include <netinet/in.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#include "boot_config.h"
#include "boot_lines.h"
#include "fake_flash.h"

static int s_socket = -1;                 /* fw.py とつないだ口 */
static const char *s_drop_reply = NULL;   /* この文字で始まる返事を 1 回だけ送らない */
static long s_drop_line_offset = -1;      /* この位置の fw の行を 1 回だけ受けない */

/* 文字を fw.py へ送る */
static void send_text(const char *text)
{
  ssize_t sent = write(s_socket, text, strlen(text));
  (void)sent;
}

/* ブートローダの返事(boot_lines.c が呼ぶ。本物は boot_uart.c) */
void boot_uart_send(const char *text)
{
  if (s_drop_reply != NULL && strncmp(text, s_drop_reply, strlen(s_drop_reply)) == 0) {
    printf("返事を落とす: %s", text);
    s_drop_reply = NULL;
    return;
  }
  send_text(text);
}

/* この行を受けなかったことにするか(--drop-line の位置の fw の行を、1 回だけ) */
static bool drop_this_line(const char *line)
{
  if (s_drop_line_offset < 0 || strncmp(line, "fw ", 3) != 0) {
    return false;
  }
  char *after = NULL;
  long offset = strtol(&line[3], &after, 10);
  if (after == &line[3] || offset != s_drop_line_offset) {
    return false;   /* 位置の数がない行(fw begin・fw end)か、ちがう位置 */
  }
  printf("行を落とす: fw %ld …\n", offset);
  s_drop_line_offset = -1;
  return true;
}

/* 口を開いて、fw.py がつなぐのを待つ。つないだ口を返す(だめなら -1) */
static int wait_for_client(int port)
{
  int listener = socket(AF_INET, SOCK_STREAM, 0);
  int reuse = 1;
  setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse));
  struct sockaddr_in address;
  memset(&address, 0, sizeof(address));
  address.sin_family = AF_INET;
  address.sin_port = htons((uint16_t)port);
  address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  if (bind(listener, (struct sockaddr *)&address, sizeof(address)) != 0 || listen(listener, 1) != 0) {
    return -1;
  }
  printf("口 %d で待っています\n", port);
  fflush(stdout);
  int client = accept(listener, NULL, NULL);
  close(listener);
  return client;
}

/* 書けた中身(走るプログラムの領域の全部)をファイルに書き出す */
static void save_app(const char *path)
{
  FILE *file = fopen(path, "wb");
  if (file == NULL) {
    return;
  }
  fwrite(fake_flash_app(), 1, APP_MAX_SIZE, file);
  fclose(file);
}

int main(int argc, char **argv)
{
  if (argc < 3) {
    printf("使い方: boot_host <口の番号> <書き出すファイル> [--app] [--quiet] [--drop-reply <文字>] [--drop-line <位置>]\n");
    return 1;
  }
  int port = atoi(argv[1]);
  const char *out_path = argv[2];
  bool in_app = false;
  bool quiet = false;
  for (int i = 3; i < argc; i++) {
    if (strcmp(argv[i], "--app") == 0) {
      in_app = true;
    } else if (strcmp(argv[i], "--quiet") == 0) {
      quiet = true;
    } else if (strcmp(argv[i], "--drop-reply") == 0 && i + 1 < argc) {
      s_drop_reply = argv[i + 1];
      i = i + 1;
    } else if (strcmp(argv[i], "--drop-line") == 0 && i + 1 < argc) {
      s_drop_line_offset = atol(argv[i + 1]);
      i = i + 1;
    }
  }
  if (!fake_flash_init()) {
    printf("Flash の代わりのメモリを 0x08000000 に置けない\n");
    return 1;
  }
  fake_flash_fill_old_app();
  s_socket = wait_for_client(port);
  if (s_socket < 0) {
    printf("口 %d を開けない\n", port);
    return 1;
  }
  if (!in_app && !quiet) {
    send_text("#BOOT ready\n");   /* boot_main.c の wait_for_firmware の始めと同じ */
  }

  /* 受けた文字を行にまとめる(boot_main.c の wait_for_firmware と同じ。XON・XOFF・0 は捨てる) */
  static char line[LINE_MAX + 1];
  uint32_t line_length = 0;
  uint8_t byte;
  while (read(s_socket, &byte, 1) == 1) {
    if (byte == 0x11U || byte == 0x13U || byte == 0U) {
      continue;
    }
    line[line_length] = (char)byte;
    line_length = line_length + 1U;
    if (byte != '\n' && line_length < LINE_MAX) {
      continue;
    }
    line[line_length] = '\0';
    line_length = 0;
    if (in_app) {
      /* 走るプログラム: fw begin を受けたら、ブートローダへ移る(App/sys/cmd.c)。ほかの行には返事をしない */
      if (strncmp(line, "fw begin", 8) == 0) {
        send_text("#REBOOT bootloader\r\n");
        usleep(50000);             /* リセットしてブートローダが起きるまで(本物は約 1ms + 5ms) */
        send_text("#BOOT ready\n");
        in_app = false;
      }
      continue;
    }
    if (drop_this_line(line)) {
      continue;
    }
    boot_lines_handle(line);
    if (boot_lines_finished()) {
      break;
    }
  }
  /* fw.py が閉じるまで待ってから閉じる。本物は走るプログラムへ移っても線はつながったまま。こちらから先に閉じると、
   * pyserial は読みかけの返事(#OK fw end)を捨てて「切れた」と失敗にする */
  while (read(s_socket, &byte, 1) == 1) {
  }
  save_app(out_path);
  close(s_socket);

  printf("書き終わった: %d、消えていない所に書こうとした: %d、外の番地: %d、外を消そうとした: %d\n",
         boot_lines_finished(), fake_flash_reprogram_count, fake_flash_bad_address_count, fake_flash_bad_erase_count);
  if (!boot_lines_finished()) {
    return 2;
  }
  if (fake_flash_reprogram_count != 0 || fake_flash_bad_address_count != 0 || fake_flash_bad_erase_count != 0) {
    return 1;
  }
  return 0;
}
