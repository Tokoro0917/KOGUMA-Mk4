/*
 * test_output.c
 * 出力（sys/output.c）と走行ログ（sys/log.c）の PC 上でのテスト。実機がなくても動く
 * ToraNeko.Mk3 の test/test_output.c から。迷路の出力のテストをクラシック（16×16。ゴールは (7, 7) など、迷路の中に入る位置）に直した（2026-11-28）
 *
 * ビルドと実行（このフォルダで）:  make
 *
 * ■ 実機の出力を確かめる（KOGUMA の test_shortpath --dump にあたる）
 *   ./test_output --dump ファイル
 *   ビューアで保存したファイル（または Tera Term のログ）を読み込み、迷路を作り直して、PC で計算した最短経路が
 *   実機の出した最短経路（DIJK_PATH）と同じかを表示する。同じなら 0、違えば 1 を返す。
 *
 * ■ ビューアの試験の見本を作る(2026-11-29)
 *   ./test_output --samples ファイル
 *   モード7 No.1(ログ出力)と同じ output_all() の出力(迷路 → 探索の判断 → 走行ログ → #DONE)を、本物のコードのまま
 *   ファイルに書く。software/viewer/test/test.js が読んで、ビューアが実機の形を読めるか確かめる
 *
 * ■ しくみ
 * 出力は printf で出るので、テストのあいだだけ画面ではなく一時ファイルに書かせ（標準出力の付け替え）、
 * あとでそのファイルを 1 行ずつ読み直して調べる。
 *
 * ■ テストの内容
 *   1. 迷路：出力を読み直して作った迷路が、元の迷路と同じか（壁・見たことのある壁）。まだ見ていない壁の数
 *   2. 迷路：読み直した迷路でもう一度出力すると、まったく同じ文字になるか（--dump の確かめ方と同じ）
 *   3. 走行ログ：行数、間隔、列、値（単位を戻して四捨五入した値）
 *   4. 走行ログ：最短走行（8ms おき）で 8 秒を超えたら、1000 行で記録をやめて full=1 になる。走行は止めない
 *   5. 出力全部：迷路 → 走行ログ → #DONE の順。ログがなければ迷路と #DONE だけ
 */
/* 標準出力の付け替え（dup、dup2、fileno）は C の決まりではなく POSIX（Linux などの決まり）の関数なので、
 * それを使うと宣言する（-std=c11 のままだと見えない） */
#define _POSIX_C_SOURCE 200809L

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "config/robot_params.h"
#include "drv/flash_memory.h"
#include "drv/uart.h"
#include "maze/dijkstra.h"
#include "maze/maze_map.h"
#include "sys/log.h"
#include "sys/params.h"
#include "sys/output.h"

/* ---------------------------------------------------------------------------
 * テスト結果の数え方
 * ------------------------------------------------------------------------- */

static int s_fail_count = 0;

/* ok が false なら失敗として数え、message を表示する */
static void check(bool ok, const char *message)
{
  if (!ok) {
    s_fail_count = s_fail_count + 1;
    printf("  失敗: %s\n", message);
  }
}

/* ---------------------------------------------------------------------------
 * 仮の UART（PC ではすぐに書けるので、待たない）
 * ------------------------------------------------------------------------- */

void uart_wait_free(uint32_t count)
{
  (void)count;
}

/* かたまりの確かめの数(drv/uart.c の代わり)。PC では printf が一時ファイルへ行くので、uart_crc_start() のときの
 * ファイルの位置を覚え、uart_crc_finish() で、そこからあとに書かれた文字の CRC32 を数える('\r' は数えない。drv/uart.c と同じ) */
static long s_crc_begin_pos = 0;

/* CRC32(zlib と同じ)に 1 文字足す(drv/uart.c と同じ式) */
static uint32_t crc32_add(uint32_t crc, uint8_t byte)
{
  crc = crc ^ byte;
  for (int i = 0; i < 8; i++) {
    if ((crc & 1U) != 0U) {
      crc = (crc >> 1) ^ 0xEDB88320U;
    } else {
      crc = crc >> 1;
    }
  }
  return crc;
}

void uart_crc_start(void)
{
  fflush(stdout);
  s_crc_begin_pos = lseek(fileno(stdout), 0, SEEK_CUR);
}

uint32_t uart_crc_finish(uint32_t *length)
{
  fflush(stdout);
  long end_pos = lseek(fileno(stdout), 0, SEEK_CUR);
  uint32_t crc = 0xFFFFFFFFU;
  uint32_t count = 0;
  for (long pos = s_crc_begin_pos; pos < end_pos; pos++) {
    uint8_t byte = 0;
    if (pread(fileno(stdout), &byte, 1, pos) != 1) {
      break;
    }
    if (byte != '\r') {
      crc = crc32_add(crc, byte);
      count = count + 1;
    }
  }
  *length = count;
  return crc ^ 0xFFFFFFFFU;
}


/* ---------------------------------------------------------------------------
 * 出力を一時ファイルに受け取って、1 行ずつ読み直す
 * ------------------------------------------------------------------------- */

#define LINE_MAX_COUNT 4400   /* 読み直す行の数の上限(MK4 のログ 4096 行 + 迷路) */
#define LINE_LENGTH 4096      /* 1 行の長さの上限（最短経路の行は長い） */

static char s_lines[LINE_MAX_COUNT][LINE_LENGTH];
static int s_line_count = 0;

static FILE *s_capture_file = NULL;
static int s_saved_stdout = -1;

/* ここから printf の行き先を、一時ファイルにする */
static void begin_capture(void)
{
  fflush(stdout);
  s_capture_file = tmpfile();
  s_saved_stdout = dup(fileno(stdout));
  dup2(fileno(s_capture_file), fileno(stdout));
}

/* printf の行き先を画面に戻し、一時ファイルに書かれた文字を 1 行ずつ s_lines に読む（行末の \r\n は取る） */
static void end_capture(void)
{
  fflush(stdout);
  dup2(s_saved_stdout, fileno(stdout));
  close(s_saved_stdout);

  rewind(s_capture_file);
  s_line_count = 0;
  while (s_line_count < LINE_MAX_COUNT && fgets(s_lines[s_line_count], LINE_LENGTH, s_capture_file) != NULL) {
    char *line = s_lines[s_line_count];
    size_t length = strlen(line);
    while (length > 0 && (line[length - 1] == '\n' || line[length - 1] == '\r')) {
      line[length - 1] = '\0';
      length = length - 1;
    }
    s_line_count = s_line_count + 1;
  }
  fclose(s_capture_file);
}

/* s_lines の begin 行目(#BEGIN)と end 行目(#END)のあいだの行から、PC と同じやり方(行 + '\n')で CRC32 と長さを求め、
 * #END の行の crc=・len= と合うかを返す(PC の mouse.py・ビューアが確かめるのと同じ) */
static bool block_crc_matches(int begin, int end)
{
  uint32_t crc = 0xFFFFFFFFU;
  unsigned long count = 0;
  for (int line = begin + 1; line < end; line++) {
    for (size_t i = 0; s_lines[line][i] != '\0'; i++) {
      crc = crc32_add(crc, (uint8_t)s_lines[line][i]);
      count = count + 1;
    }
    crc = crc32_add(crc, '\n');
    count = count + 1;
  }
  crc = crc ^ 0xFFFFFFFFU;
  unsigned long expected_crc = crc;
  char expected[80];
  snprintf(expected, sizeof(expected), "crc=%08lx len=%lu", expected_crc, count);
  return strstr(s_lines[end], expected) != NULL;
}

/* text で始まる最初の行の番号。なければ -1 */
static int find_line(const char *text)
{
  for (int i = 0; i < s_line_count; i++) {
    if (strncmp(s_lines[i], text, strlen(text)) == 0) {
      return i;
    }
  }
  return -1;
}

/* ---------------------------------------------------------------------------
 * 迷路の出力を読み直す
 * ------------------------------------------------------------------------- */

/* ROW・COL・LROW・LCOL の値（線の番号 0〜MAZE_SIZE） */
static unsigned long s_row[MAZE_SIZE + 1];
static unsigned long s_col[MAZE_SIZE + 1];
static unsigned long s_lrow[MAZE_SIZE + 1];
static unsigned long s_lcol[MAZE_SIZE + 1];

/* 読み直した行から、ROW・COL・LROW・LCOL を読む。全部そろっていれば true */
static bool read_maze_lines(void)
{
  int found = 0;
  for (int i = 0; i < s_line_count; i++) {
    char name[8];
    int line;
    unsigned long value;
    if (sscanf(s_lines[i], "%7s %d %lx", name, &line, &value) != 3) {
      continue;
    }
    if (line < 0 || line > MAZE_SIZE) {
      continue;
    }
    if (strcmp(name, "ROW") == 0) {
      s_row[line] = value;
      found = found + 1;
    } else if (strcmp(name, "COL") == 0) {
      s_col[line] = value;
      found = found + 1;
    } else if (strcmp(name, "LROW") == 0) {
      s_lrow[line] = value;
      found = found + 1;
    } else if (strcmp(name, "LCOL") == 0) {
      s_lcol[line] = value;
      found = found + 1;
    }
  }
  return found == 4 * (MAZE_SIZE + 1);
}

/* value の i 番目の桁（2 進数）が 1 か。2 で i 回割ると、i 番目の桁がいちばん下の桁になるので、それが奇数か調べる */
static bool digit_is_one(unsigned long value, int i)
{
  for (int step = 0; step < i; step++) {
    value = value / 2;
  }
  if (value % 2 == 1) {
    return true;
  }
  return false;
}

/* 見たことがあるか（seen）と、壁があるか（wall）から、壁の状態を決める */
static wall_state_t state_from(bool seen, bool wall)
{
  if (!seen) {
    return WALL_UNKNOWN;
  }
  if (wall) {
    return WALL_EXIST;
  }
  return WALL_NONE;
}

/* 読んだ ROW・COL・LROW・LCOL から、迷路の地図（maze_map）を作り直す */
static void rebuild_maze(void)
{
  maze_map_init();
  for (int line = 0; line <= MAZE_SIZE; line++) {
    for (int i = 0; i < MAZE_SIZE; i++) {
      wall_state_t row_state = state_from(digit_is_one(s_lrow[line], i), digit_is_one(s_row[line], i));
      wall_state_t col_state = state_from(digit_is_one(s_lcol[line], i), digit_is_one(s_col[line], i));
      if (line < MAZE_SIZE) {
        maze_map_set_wall(i, line, DIR_SOUTH, row_state);
        maze_map_set_wall(line, i, DIR_WEST, col_state);
      } else {
        maze_map_set_wall(i, MAZE_SIZE - 1, DIR_NORTH, row_state);
        maze_map_set_wall(MAZE_SIZE - 1, i, DIR_EAST, col_state);
      }
    }
  }
}

/* ---------------------------------------------------------------------------
 * 迷路の写しと、テスト用の迷路
 * ------------------------------------------------------------------------- */

static wall_state_t s_copy[MAZE_SIZE][MAZE_SIZE][4];

/* 今の地図を写す */
static void copy_map(void)
{
  for (int x = 0; x < MAZE_SIZE; x++) {
    for (int y = 0; y < MAZE_SIZE; y++) {
      for (int i = 0; i < 4; i++) {
        s_copy[x][y][i] = maze_map_get_wall(x, y, (direction_t)i);
      }
    }
  }
}

/* 今の地図が、写しと同じか */
static bool same_as_copy(void)
{
  for (int x = 0; x < MAZE_SIZE; x++) {
    for (int y = 0; y < MAZE_SIZE; y++) {
      for (int i = 0; i < 4; i++) {
        if (s_copy[x][y][i] != maze_map_get_wall(x, y, (direction_t)i)) {
          return false;
        }
      }
    }
  }
  return true;
}

/* 決まった順に乱数を出す（毎回同じ迷路になるように、自分で作る） */
static unsigned int s_random_seed = 1;

static int random_below(int limit)
{
  s_random_seed = s_random_seed * 1103515245u + 12345u;
  return (int)((s_random_seed / 65536u) % (unsigned int)limit);
}

/* 壁の状態をでたらめに入れた迷路を作る（あり・なし・まだ見ていない）。
 * 内側の壁の known_percent [%] くらいを見たことにし、見た壁の wall_percent [%] くらいを「あり」にする */
static void make_random_map(int known_percent, int wall_percent)
{
  maze_map_init();
  for (int x = 0; x < MAZE_SIZE; x++) {
    for (int y = 0; y < MAZE_SIZE; y++) {
      if (y + 1 < MAZE_SIZE && random_below(100) < known_percent) {
        if (random_below(100) < wall_percent) {
          maze_map_set_wall(x, y, DIR_NORTH, WALL_EXIST);
        } else {
          maze_map_set_wall(x, y, DIR_NORTH, WALL_NONE);
        }
      }
      if (x + 1 < MAZE_SIZE && random_below(100) < known_percent) {
        if (random_below(100) < wall_percent) {
          maze_map_set_wall(x, y, DIR_EAST, WALL_EXIST);
        } else {
          maze_map_set_wall(x, y, DIR_EAST, WALL_NONE);
        }
      }
    }
  }
}

/* まだ見ていない壁の数（1 枚の壁は 2 つの区画から見えるので、北と東だけ数える。外周は見たことにしてある） */
static int count_unknown(void)
{
  int count = 0;
  for (int x = 0; x < MAZE_SIZE; x++) {
    for (int y = 0; y < MAZE_SIZE; y++) {
      if (maze_map_get_wall(x, y, DIR_NORTH) == WALL_UNKNOWN) {
        count = count + 1;
      }
      if (maze_map_get_wall(x, y, DIR_EAST) == WALL_UNKNOWN) {
        count = count + 1;
      }
    }
  }
  return count;
}

/* ---------------------------------------------------------------------------
 * 実機の出力を確かめる（--dump）
 * ------------------------------------------------------------------------- */

/* s_lines に読んだ出力の迷路から、PC で最短経路を計算し、出力の DIJK_PATH と同じか調べる。
 * 同じなら true。verbose なら結果を表示する */
static bool check_dump(bool verbose)
{
  int begin = find_line("#BEGIN MAZE");
  if (begin < 0 || !read_maze_lines()) {
    if (verbose) {
      printf("迷路（#BEGIN MAZE と ROW・COL・LROW・LCOL）が見つからない\n");
    }
    return false;
  }
  int goal_x = 0;
  int goal_y = 0;
  int size = 0;
  if (sscanf(s_lines[begin], "#BEGIN MAZE size=%d goal_x=%d goal_y=%d", &size, &goal_x, &goal_y) != 3) {
    if (verbose) {
      printf("#BEGIN MAZE の行が読めない: %s\n", s_lines[begin]);
    }
    return false;
  }

  /* 実機の出した最短経路の行（なければ NO PATH の行）を覚えておく */
  static char robot_path[LINE_LENGTH];
  int path_line = find_line("DIJK_PATH:");
  if (path_line < 0) {
    path_line = find_line("NO PATH");
  }
  robot_path[0] = '\0';
  if (path_line >= 0) {
    strcpy(robot_path, s_lines[path_line]);
  }

  /* 迷路を作り直して、PC でもう一度出力し、最短経路の行を比べる */
  rebuild_maze();
  begin_capture();
  output_maze(goal_x, goal_y);
  end_capture();
  int pc_line = find_line("DIJK_PATH:");
  if (pc_line < 0) {
    pc_line = find_line("NO PATH");
  }
  bool same = (pc_line >= 0 && strcmp(s_lines[pc_line], robot_path) == 0);

  if (verbose) {
    printf("迷路 %dx%d、ゴール (%d, %d) から 2×2、まだ見ていない壁 %d 枚\n", size, size, goal_x, goal_y, count_unknown());
    printf("実機: %s\n", robot_path);
    if (pc_line >= 0) {
      printf("PC  : %s\n", s_lines[pc_line]);
    }
    if (same) {
      printf("robot output: same as PC（実機と PC の最短経路は同じ）\n");
    } else {
      printf("robot output: DIFFERENT from PC（実機と PC の最短経路が違う）\n");
    }
  }
  return same;
}

/* ./test_output --dump ファイル */
static int run_dump(const char *path)
{
  FILE *file = fopen(path, "r");
  if (file == NULL) {
    printf("ファイルが開けない: %s\n", path);
    return 1;
  }
  s_line_count = 0;
  while (s_line_count < LINE_MAX_COUNT && fgets(s_lines[s_line_count], LINE_LENGTH, file) != NULL) {
    char *line = s_lines[s_line_count];
    size_t length = strlen(line);
    while (length > 0 && (line[length - 1] == '\n' || line[length - 1] == '\r')) {
      line[length - 1] = '\0';
      length = length - 1;
    }
    s_line_count = s_line_count + 1;
  }
  fclose(file);

  if (check_dump(true)) {
    return 0;
  }
  return 1;
}

/* ---------------------------------------------------------------------------
 * 1・2. 迷路
 * ------------------------------------------------------------------------- */

/* 出力の DIJK_CELLS の行を全部読み、通る区画の並びが正しいか調べる(ゴールは左下 (goal_x, goal_y) の 2×2) */
static void check_route_cells(int goal_x, int goal_y)
{
  int cell_x[ROUTE_CELL_MAX];
  int cell_y[ROUTE_CELL_MAX];
  int count = 0;
  bool short_lines = true;  /* どの行も CELLS_PER_LINE(16)区画以下か */
  for (int i = 0; i < s_line_count; i++) {
    if (strncmp(s_lines[i], "DIJK_CELLS:", 11) != 0) {
      continue;
    }
    int in_line = 0;
    char *word = strtok(s_lines[i] + 11, " \r\n");
    while (word != NULL && count < ROUTE_CELL_MAX) {
      sscanf(word, "%d,%d", &cell_x[count], &cell_y[count]);
      count = count + 1;
      in_line = in_line + 1;
      word = strtok(NULL, " \r\n");
    }
    if (in_line > 16) {
      short_lines = false;
    }
  }
  check(count == dijkstra_get_route_length(), "DIJK_CELLS の区画の数が、ダイクストラの道の長さと同じ");
  check(count >= 2 && cell_x[0] == 0 && cell_y[0] == 0 && cell_x[1] == 0 && cell_y[1] == 1,
        "DIJK_CELLS は、スタート (0,0) → (0,1) から始まる");
  bool neighbors = true;  /* となりの区画へ 1 つずつ進んでいるか */
  for (int i = 1; i < count; i++) {
    int step = abs(cell_x[i] - cell_x[i - 1]) + abs(cell_y[i] - cell_y[i - 1]);
    if (step != 1) {
      neighbors = false;
    }
  }
  check(neighbors, "DIJK_CELLS は、となりの区画へ 1 つずつ進む");
  bool in_goal = count > 0 && cell_x[count - 1] >= goal_x && cell_x[count - 1] < goal_x + 2
                 && cell_y[count - 1] >= goal_y && cell_y[count - 1] < goal_y + 2;
  check(in_goal, "DIJK_CELLS は、ゴールの区画で終わる");
  check(short_lines && count > 16, "DIJK_CELLS は 1 行に 16 区画までで、続きは次の行に書く");
}

static void test_maze_output(void)
{
  printf("[1] 迷路：出力を読み直すと、元の迷路と同じになる\n");
  int fail_count = 0;
  int goal_x = 10;  /* ゴールの x を 10、11、…、14、10、… と順に変える */
  for (int i = 0; i < 50; i++) {
    s_random_seed = (unsigned int)(i + 1);
    make_random_map(i * 2, 40);   /* 見たことのある壁の割合を、0% から 98% まで変える */
    copy_map();
    int unknown_count = count_unknown();

    begin_capture();
    output_maze(goal_x, 12);
    end_capture();
    goal_x = goal_x + 1;
    if (goal_x > 14) {
      goal_x = 10;
    }

    bool ok = read_maze_lines();
    int unknown_line = find_line("unknown walls:");
    int printed_unknown = -1;
    if (unknown_line >= 0) {
      sscanf(s_lines[unknown_line], "unknown walls: %d", &printed_unknown);
    }
    if (printed_unknown != unknown_count) {
      ok = false;
    }
    if (find_line("#BEGIN MAZE size=16") != 0 && find_line("#BEGIN MAZE size=16") != 1) {
      ok = false;
    }
    if (find_line("#END MAZE") < 0) {
      ok = false;
    }
    rebuild_maze();
    if (!same_as_copy()) {
      ok = false;
    }
    if (!ok) {
      fail_count = fail_count + 1;
    }
  }
  printf("  元と違った迷路: %d 個（50 個中）\n", fail_count);
  check(fail_count == 0, "出力を読み直すと、壁・見たことのある壁・まだ見ていない壁の数が元と同じ");

  printf("[2] 迷路：読み直した迷路でもう一度計算した最短経路が、出力と同じ（--dump の確かめ方）\n");
  int differ_count = 0;
  int path_count = 0;
  int known_percent = 90;  /* 見たことのある壁の割合を、90、91、…、100、90、… と順に変える */
  for (int i = 0; i < 50; i++) {
    s_random_seed = (unsigned int)(i + 101);
    make_random_map(known_percent, 15);   /* ほとんど見てあり、壁が少ない（最短経路があることが多い） */
    known_percent = known_percent + 1;
    if (known_percent > 100) {
      known_percent = 90;
    }
    begin_capture();
    output_maze(7, 7);
    end_capture();
    if (find_line("DIJK_PATH:") >= 0) {
      path_count = path_count + 1;
    }
    if (!check_dump(false)) {
      differ_count = differ_count + 1;
    }
  }
  printf("  最短経路があった迷路 %d 個、出力と違った迷路 %d 個（50 個中）\n", path_count, differ_count);
  check(differ_count == 0, "読み直した迷路の最短経路が、出力の DIJK_PATH（なければ NO PATH）と同じ");
  check(path_count >= 25, "最短経路のある迷路も十分に試している");

  /* 確かめ方が、違うときに「違う」と言えるか：出力の DIJK_PATH の行を書き換えてから確かめる */
  s_random_seed = 8;   /* この迷路には最短経路がある（下の --dump の確かめでも使う） */
  make_random_map(100, 15);
  begin_capture();
  output_maze(7, 7);
  end_capture();
  int path_line = find_line("DIJK_PATH:");
  check(path_line >= 0, "壁が全部わかっていて少ない迷路には、最短経路がある");
  if (path_line >= 0) {
    strcat(s_lines[path_line], " 直進2");
  }
  check(!check_dump(false), "実機の最短経路が PC と違えば、違うと言う");

  /* 通る区画の並び(DIJK_CELLS。ビューアが線を描く)。同じ迷路で、遠いゴール (12,12) にして、
   * 道が 16 区画より長くなり、行が分かれるようにして調べる */
  s_random_seed = 8;
  make_random_map(100, 15);
  begin_capture();
  output_maze(12, 12);
  end_capture();
  check(find_line("DIJK_PATH:") >= 0, "壁が全部わかっていて少ない迷路には、遠いゴール (12,12) への最短経路もある");
  check_route_cells(12, 12);

  /* ./test_output --dump と同じ：出力をファイルに保存して、そのファイルを確かめる */
  s_random_seed = 8;
  make_random_map(100, 15);
  const char *dump_path = "test_output_dump.txt";
  FILE *dump_file = fopen(dump_path, "w");
  if (dump_file == NULL) {
    check(false, "--dump を試すためのファイルが作れない");
    return;
  }
  fflush(stdout);
  int saved = dup(fileno(stdout));
  dup2(fileno(dump_file), fileno(stdout));
  output_all(7, 7);
  fflush(stdout);
  dup2(saved, fileno(stdout));
  close(saved);
  fclose(dump_file);
  printf("  --dump で保存したファイルを確かめる:\n");
  check(run_dump(dump_path) == 0, "保存したファイルを --dump で確かめると、同じと言う");
  remove(dump_path);

  /* ゴールの左下は、#BEGIN MAZE の行に書く（ビューアがゴールを描くのに使う） */
  maze_map_init();
  begin_capture();
  output_maze(10, 3);
  end_capture();
  check(find_line("#BEGIN MAZE size=16 goal_x=10 goal_y=3") >= 0, "#BEGIN MAZE の行に、ゴールの左下の位置を書く");
  check(find_line("#END MAZE crc=") >= 0 && block_crc_matches(find_line("#BEGIN MAZE"), find_line("#END MAZE")),
        "#END MAZE の crc=・len= が、あいだの行と合う");
  check(find_line("NO PATH") >= 0, "何も見ていない迷路では、最短経路がない（まだ見ていない壁は「あり」とみなす）");
}

/* ---------------------------------------------------------------------------
 * 3・4. 走行ログ
 * ------------------------------------------------------------------------- */

/* log.c が使う関数の仮のもの(MK4 の current・sensor のログ用。このテストでは run だけを調べる) */
float current_ctrl_get_left_target_mA(void) { return 0.0f; }
float current_ctrl_get_right_target_mA(void) { return 0.0f; }
float current_ctrl_get_left_duty(void) { return 0.0f; }
float current_ctrl_get_right_duty(void) { return 0.0f; }
float current_get_left_mA(void) { return 0.0f; }
float current_get_right_mA(void) { return 0.0f; }
float current_get_battery_v(void) { return 12.0f; }
float odometry_get_left_speed_mm_s(void) { return 0.0f; }
float odometry_get_right_speed_mm_s(void) { return 0.0f; }
float odometry_get_distance_mm(void) { return 0.0f; }
float imu_get_angle_deg(void) { return 0.0f; }
uint16_t wall_get_dark(int num) { (void)num; return 0; }
uint16_t wall_get_lit_a(int num) { (void)num; return 0; }
uint16_t wall_get_lit_b(int num) { (void)num; return 0; }
uint16_t wall_get_extra(int num) { (void)num; return 0; }
float params_get(param_id_t id) { (void)id; return 0.0f; }
int32_t wall_ctrl_get_front_left(void) { return 300; }
int32_t wall_ctrl_get_left(void) { return 1200; }
int32_t wall_ctrl_get_right(void) { return 34; }
int32_t wall_ctrl_get_front_right(void) { return 310; }
static uint32_t s_fake_ms = 0;  /* 仮の時計 [ms](探索の判断のログの t_ms) */
uint32_t timebase_get_ms(void) { return s_fake_ms; }
float odometry_get_speed_mm_s(void) { return 500.0f; }

/* 仮の Flash(ログの保存場所。drv/flash_memory.c の代わり) */
static uint8_t s_fake_flash[2][270336];  /* 264KB(ログ)と 48KB(探索の判断)。大きいほうにそろえた */
uint32_t flash_memory_get_block_bytes(flash_block_t block)
{
  if (block == FLASH_BLOCK_EXPLORE) {
    return 49152;
  }
  return 270336;
}
bool flash_memory_erase_block(flash_block_t block)
{
  memset(s_fake_flash[block], 0xFF, sizeof(s_fake_flash[block]));
  return true;
}
bool flash_memory_write_block16(flash_block_t block, uint32_t offset, const uint8_t data[16])
{
  if (offset + 16 > flash_memory_get_block_bytes(block)) {
    return false;
  }
  for (int i = 0; i < 16; i++) {
    if (s_fake_flash[block][offset + i] != 0xFF) {
      return false;  /* 消したあとにしか書けない */
    }
  }
  memcpy(&s_fake_flash[block][offset], data, 16);
  return true;
}
void flash_memory_read_block(flash_block_t block, uint32_t offset, uint8_t data[], uint32_t length)
{
  memcpy(data, &s_fake_flash[block][offset], length);
}

/* i 回目に記録する値(テスト用に、i から決める。列は docs/log.md の 2 章) */
static log_values_t make_values(int i)
{
  log_values_t values = {0};
  values.distance_mm = 1000.0f + i * 0.5f;
  values.speed_mm_s = i * 1.0f;
  values.speed_target_mm_s = 500.0f;
  values.accel_mm_s2 = -9806.6f;      /* 10 mm/s² 単位なので -9810 になる */
  values.accel_target_mm_s2 = 6000.0f;
  values.speed_left_mm_s = 498.0f;
  values.speed_right_mm_s = 502.0f;
  values.omega_deg_s = 12.34f;
  values.omega_target_deg_s = -45.67f;
  values.angle_deg = 90.0f;
  values.angle_target_deg = 91.26f;   /* 0.1 deg 単位なので 91.3 になる */
  values.current_target_left_mA = 812.4f;
  values.current_target_right_mA = -100.0f;
  values.current_left_mA = 790.0f;
  values.current_right_mA = -95.0f;
  values.duty_left = 0.4567f;         /* 0.1 % 単位なので 45.7 % になる */
  values.duty_right = -0.1f;
  values.battery_v = 11.8234f;        /* mV 単位なので 11.823 になる */
  values.sensor_fl = 300;
  values.sensor_l = 1200;
  values.sensor_r = 34;
  values.sensor_fr = 310;
  values.wall_dist_left_mm = 41.26f;
  values.wall_dist_right_mm = 48.0f;
  values.wall_dist_front_mm = 120.0f;
  values.wall_used = 3;
  values.wall_error = -2.5f;
  values.wall_out_deg_s = 7.0f;
  values.fan_current_mA = 1500.0f;
  values.phase = LOG_PHASE_TURN;
  values.flags = 2;
  return values;
}

static void test_log(void)
{
  printf("[3] 走行ログ:行数、間隔、列、値\n");

  /* 1ms おき:4kHz の処理 4 回に 1 行。600 回呼ぶと 150 行 */
  log_set_kind(LOG_KIND_RUN);
  log_start(1);
  for (int i = 0; i < 600; i++) {
    log_record(make_values(i));
  }
  log_stop();
  check(log_get_count() == 150, "1ms おきなら、4kHz の処理 4 回に 1 行");
  check(!log_is_full(), "いっぱいではない");

  begin_capture();
  log_print();
  end_capture();
  int begin = find_line("#BEGIN LOG");
  check(begin >= 0 && strcmp(s_lines[begin], "#BEGIN LOG kind=run dt=0.00100 n=150 div=1 full=0") == 0,
        "1 行目は #BEGIN LOG kind=run dt=0.00100 n=150 div=1 full=0");
  check(begin >= 0 && strcmp(s_lines[begin + 1],
        "t,x,v,v_target,a,a_target,v_L,v_R,w,w_target,angle,angle_target,i_L_target,i_R_target,i_L,i_R,"
        "duty_L,duty_R,batt,s_FL,s_L,s_R,s_FR,dist_L,dist_R,dist_F,wall_err,wall_out,fan_i,wall,phase,flags") == 0,
        "2 行目は docs/log.md の 2 章の列名");
  int end = find_line("#END LOG");
  check(end - begin - 2 == 150, "値の行が 150 行");
  check(end >= 0 && strncmp(s_lines[end], "#END LOG crc=", 13) == 0, "#END LOG に crc= と len= が付く");
  check(end >= 0 && block_crc_matches(begin, end), "#END LOG の crc=・len= が、あいだの行(行 + \\n)と合う");

  /* 1 行目は最初に呼んだときの値(i = 0)。11 行目は i = 40 */
  const char *row_rest = "500,-9810,6000,498,502,12.3,-45.7,90.0,91.3,812,-100,790,-95,45.7,-10.0,11.823,"
                         "300,1200,34,310,41.3,48.0,120.0,-2.5,7.0,1500,3,4,2";
  char expected[400];
  snprintf(expected, sizeof(expected), "0.0000,0.0,0,%s", row_rest);
  check(begin >= 0 && strcmp(s_lines[begin + 2], expected) == 0, "1 行目:単位を戻した値(四捨五入)");
  snprintf(expected, sizeof(expected), "0.0100,20.0,40,%s", row_rest);
  check(begin >= 0 && strcmp(s_lines[begin + 12], expected) == 0, "11 行目:時刻 0.010 s、走った距離 20mm(記録を始めてから)、速度 40");
  if (begin >= 0) {
    printf("  例: %s\n", s_lines[begin + 12]);
  }

  /* 入りきらない値は、端にそろえる */
  log_start(1);
  log_values_t big = make_values(0);
  big.speed_mm_s = 100000.0f;
  big.omega_deg_s = -5000.0f;
  log_record(big);
  log_stop();
  begin_capture();
  log_print();
  end_capture();
  begin = find_line("#BEGIN LOG");
  check(begin >= 0 && strncmp(s_lines[begin + 2], "0.0000,0.0,32767,500,", 21) == 0, "入りきらない速さは 32767 にそろえる");
  check(begin >= 0 && strstr(s_lines[begin + 2], ",-3276.7,") != NULL, "角速度は 0.1 単位なので -3276.7 にそろえる");

  printf("[4] 走行ログ:直前をいつも残す(8ms おきで 40 秒走ったとき。docs/log.md の 1 章)\n");
  log_start(8);
  int call_count = 40 * CTRL_FREQ_HZ;   /* 40 秒ぶん → 5000 行。入るのは 4096 行 */
  for (int i = 0; i < call_count; i++) {
    log_record(make_values(i));
  }
  log_stop();
  check(log_get_count() == 4096, "入るだけ(4096 行)残す");
  check(log_is_full(), "一周した(古い行を上書きした)ことがわかる");

  begin_capture();
  log_print();
  end_capture();
  begin = find_line("#BEGIN LOG");
  end = find_line("#END LOG");
  check(begin >= 0 && strcmp(s_lines[begin], "#BEGIN LOG kind=run dt=0.00800 n=4096 div=8 full=1") == 0,
        "1 行目は #BEGIN LOG kind=run dt=0.00800 n=4096 div=8 full=1");
  check(end - begin - 2 == 4096, "値の行が 4096 行");
  /* 残っているいちばん古い行は 5000 − 4096 = 904 行目(呼んだのは 904 × 32 = 28928 回目)。走った距離は記録を始めてから */
  check(begin >= 0 && strncmp(s_lines[begin + 2], "0.0000,14464.0,28928,", 21) == 0,
        "最初の行は、残っているいちばん古い行(28928 回目。距離 14464mm)");
  check(end > 0 && strncmp(s_lines[end - 1], "32.7600,", 8) == 0, "最後の行は 32.76 秒(4095 × 8ms)");
  if (end > 0) {
    printf("  最初の行: %.40s…\n", s_lines[begin + 2]);
  }

  /* もう一度始めると、前のログは消えて最初から */
  log_start(2);
  for (int i = 0; i < 80; i++) {
    log_record(make_values(i));
  }
  log_stop();
  check(log_get_count() == 10 && !log_is_full(), "2ms おき:4kHz の処理 8 回に 1 行。始め直すと前のログは消える");

  printf("[4b] 探索の判断のログ(docs/log.md の 5 章)\n");
  s_fake_ms = 1000;
  log_explore_start();
  s_fake_ms = 1180;
  log_record_explore(0, 1, 0, false, true, false, 0, 120);
  s_fake_ms = 1360;
  log_record_explore(0, 2, 1, true, false, true, 2, 70000);
  begin_capture();
  log_print_explore();
  end_capture();
  begin = find_line("#BEGIN EXPLORE");
  check(begin >= 0 && strcmp(s_lines[begin], "#BEGIN EXPLORE n=2") == 0, "1 行目は #BEGIN EXPLORE n=2");
  check(begin >= 0 && strcmp(s_lines[begin + 1], "t_ms,cell_x,cell_y,dir,wall_F,wall_L,wall_R,s_FL,s_L,s_R,s_FR,action,calc_us,v") == 0,
        "2 行目は docs/log.md の 5 章の列名");
  check(begin >= 0 && strcmp(s_lines[begin + 2], "180,0,1,0,0,1,0,300,1200,34,310,0,120,500") == 0, "1 行目の値(時刻は探索の始めから)");
  check(begin >= 0 && strcmp(s_lines[begin + 3], "360,0,2,1,1,0,1,300,1200,34,310,2,65535,500") == 0, "計算の時間は 65535µs で頭打ち");
  check(find_line("#END EXPLORE") == begin + 4, "最後は #END EXPLORE");
  check(find_line("#END EXPLORE") >= 0 && block_crc_matches(begin, find_line("#END EXPLORE")),
        "#END EXPLORE の crc=・len= が、あいだの行と合う");

  printf("[4c] Flash に残して、戻す\n");
  flash_memory_erase_block(FLASH_BLOCK_LOG);
  flash_memory_erase_block(FLASH_BLOCK_EXPLORE);
  check(!log_load_from_flash(), "残したことがなければ戻さない");
  log_start(8);
  for (int i = 0; i < 40 * CTRL_FREQ_HZ; i++) {
    log_record(make_values(i));  /* [4] と同じ、一周したログ */
  }
  log_stop();
  begin_capture();
  log_print();
  log_print_explore();
  end_capture();
  int before_count = s_line_count;
  char before_first[200];
  char before_last[200];
  strncpy(before_first, s_lines[find_line("#BEGIN LOG") + 2], sizeof(before_first) - 1);
  before_first[sizeof(before_first) - 1] = '\0';
  strncpy(before_last, s_lines[find_line("#END LOG") - 1], sizeof(before_last) - 1);
  before_last[sizeof(before_last) - 1] = '\0';
  check(log_save_to_flash(), "Flash に残せる");
  log_start(1);          /* 電源を入れ直したことにする(RAM のログを消す) */
  log_stop();
  log_explore_start();
  check(!log_has_data() && log_get_explore_count() == 0, "(確かめ)RAM のログは消えた");
  check(log_load_from_flash(), "Flash から戻せる");
  begin_capture();
  log_print();
  log_print_explore();
  end_capture();
  check(s_line_count == before_count, "戻したログは、残す前と同じ行数");
  check(strcmp(s_lines[find_line("#BEGIN LOG") + 2], before_first) == 0, "最初の行が同じ(一周したログの古い順も同じ)");
  check(strcmp(s_lines[find_line("#END LOG") - 1], before_last) == 0, "最後の行が同じ");
  check(find_line("#BEGIN EXPLORE n=2") >= 0, "探索の判断も戻る");
  s_fake_flash[FLASH_BLOCK_LOG][100] = s_fake_flash[FLASH_BLOCK_LOG][100] + 1;  /* 中身を壊す */
  log_start(1);
  log_stop();
  log_explore_start();
  log_load_from_flash();
  check(!log_has_data(), "壊れたログは戻さない(確かめの数が合わない)");
}

/* ---------------------------------------------------------------------------
 * 5. 出力全部
 * ------------------------------------------------------------------------- */

static void test_output_all(void)
{
  printf("[5] 出力全部：迷路 → 走行ログ → #DONE\n");

  /* ログがある */
  maze_map_init();
  log_start(1);
  for (int i = 0; i < 20; i++) {
    log_record(make_values(i));
  }
  log_stop();
  begin_capture();
  output_all(7, 7);
  end_capture();
  int maze_line = find_line("#BEGIN MAZE");
  int log_line = find_line("#BEGIN LOG");
  int done_line = find_line("#DONE");
  check(maze_line >= 0 && log_line > maze_line && done_line > log_line, "迷路 → 走行ログ → #DONE の順");
  check(done_line == s_line_count - 1, "#DONE が最後の行");

  /* ログがない（電源を入れてから走っていない）：ログは出さない。
   * log.c の中の「記録した行数」を 0 に戻すため、記録しないまま始めてやめる */
  log_start(1);
  log_stop();
  begin_capture();
  output_all(7, 7);
  end_capture();
  check(find_line("#BEGIN LOG") < 0, "ログがなければ、走行ログは出さない");
  check(find_line("#BEGIN MAZE") >= 0 && find_line("#DONE") >= 0, "迷路と #DONE は出す");
}

/* ---------------------------------------------------------------------------
 * main
 * ------------------------------------------------------------------------- */

/* ./test_output --samples ファイル:モード7 No.1 と同じ出力(output_all())を、ファイルに書く(ビューアの試験の見本) */
static int write_samples(const char *path)
{
  /* 迷路:壁が全部わかっていて少ない迷路(最短経路がある。上の test_maze_output() と同じ種) */
  s_random_seed = 8;
  make_random_map(100, 15);

  /* 探索の判断:スタートから北へ 10 区画、毎回「直進」を選んだことにする */
  log_explore_start();
  for (int i = 0; i < 10; i++) {
    s_fake_ms = (uint32_t)(i * 360);
    log_record_explore(0, i, 0, false, true, true, 0, 50 + i);
  }

  /* 走行ログ:1ms おきに 300 行(0.3 秒)。値は make_values() から、速さと向きを少しずつ変える */
  log_set_kind(LOG_KIND_RUN);
  log_start(1);
  for (int i = 0; i < 1200; i++) {
    log_values_t values = make_values(i);
    values.speed_mm_s = i * 0.5f;
    values.angle_deg = i * 0.05f;
    values.angle_target_deg = i * 0.05f + 0.5f;
    log_record(values);
  }
  log_stop();

  FILE *file = fopen(path, "w+");  /* 読み書き:#END の確かめの数を、書いた文字を読み直して数える(上の uart_crc_finish) */
  if (file == NULL) {
    printf("書けない: %s\n", path);
    return 1;
  }
  fflush(stdout);
  int saved = dup(fileno(stdout));
  dup2(fileno(file), fileno(stdout));
  output_all(7, 7);
  fflush(stdout);
  dup2(saved, fileno(stdout));
  close(saved);
  fclose(file);
  printf("書きました: %s\n", path);
  return 0;
}

int main(int argc, char **argv)
{
  if (argc == 3 && strcmp(argv[1], "--dump") == 0) {
    return run_dump(argv[2]);
  }
  if (argc == 3 && strcmp(argv[1], "--samples") == 0) {
    return write_samples(argv[2]);
  }

  test_maze_output();
  test_log();
  test_output_all();

  if (s_fail_count == 0) {
    printf("すべて成功\n");
    return 0;
  }
  printf("失敗: %d 件\n", s_fail_count);
  return 1;
}
