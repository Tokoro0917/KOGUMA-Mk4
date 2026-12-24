/*
 * encoder.c
 * タイヤの回転の読み取り(AS5147U × 2、SPI1。磁石はタイヤの軸に付いている)
 * ToraNeko.Mk3 の App/drv/encoder.c(AS5047P)から。2026-11-28 に MT6835 にしたが、MT6835 の在庫がないので
 * 2026-12-12 に AS5147U(ToraNeko の AS5047P と同じ ams の仲間)に替えた。数え方(total)・向きの合わせ方は同じ
 *
 * ■ AS5147U との通信(SPI、モード 1、7.5MHz。データシート V1.00 の 6.5 章)
 * 1 回のやり取りは 24 ビット(3 バイト)。CS を Low にしているあいだに 3 バイトを送り、同時に 3 バイトを受け取る。
 *   送る 3 バイト    : 「0」「読む = 1」「番地(14 ビット)」の 16 ビット + CRC(1 バイト)
 *   受け取る 3 バイト: 「警告」「エラー」「中身(14 ビット)」の 16 ビット + CRC(1 バイト)
 * AS5147U は「1 つ前のやり取りで頼まれたもの」を返す(ToraNeko の AS5047P と同じ)。頼まれた値は、
 * そのやり取りの終わり(CS を High にした瞬間)に用意される。そこで角度は 2 回のやり取りで読む:
 *   1 回目: 角度(ANGLECOM、番地 0x3FFF)を頼む(受け取ったものは前の頼みの答えなので捨てる)
 *   2 回目: NOP(番地 0x0000、何もしない)を頼み、1 回目の答え = 1 回目の終わりの角度を受け取る
 * 「左の 1 回目 → 右の 1 回目 → 左の 2 回目 → 右の 2 回目」の順にすると、同じ IC とのやり取りのあいだに
 * CS を High にしておく時間(350ns 以上)が、もう片方とのやり取りでとれる。
 *
 * ■ 警告とエラー
 * 受け取った 16 ビットのいちばん上のビットが「警告」、2 番目が「エラー」(データシートの表 19)。
 *   警告: 磁界が弱すぎる・強すぎる(AGC が端まで行った)など。角度はそのまま使い、警告の回数だけ数える。
 *         ToraNeko の実機(同じ磁石の付け方)では、AS5047P がいつも「磁界が弱い」だった(docs/spec.md の
 *         「エンコーダの磁石の磁界」)ので、警告で角度を捨てると、ずっと読めなくなるおそれがあるため
 *   エラー: 磁界が半分より弱い・SPI の CRC が合わない など。その回の角度は捨てて、エラーの回数を数える。
 *         エラーの中身(ERRFL、番地 0x0001)を読むと印が消える(読まないと立ったまま)ので、そのとき読んでおく
 * CRC が合わないとき(線のノイズなど)も、その回の角度は捨てて、エラーの回数を数える。
 *
 * ■ SPI1 の設定を直す
 * Core/Src/spi.c(CubeMX の生成の場所。USER CODE の外は直さない)は、MT6835 に合わせたモード 3・15MHz のまま。
 * AS5147U はモード 1(クロックの休みが Low、2 つ目の辺で読む)・10MHz までなので、encoder_init() で
 * hspi1 の設定を書き換えて HAL_SPI_Init をやり直す(SPI1 を使うのはエンコーダだけ)。
 *
 * ■ 左右と向き
 * 左右のタイヤは向かい合わせなので、機体が前に進むとき、片方の角度は増え、もう片方は減る。
 * 前に進むと total が増えるように、ENCODER_*_SIGN で向きを合わせる(実機で確かめる。今は ToraNeko と同じ仮の値)。
 *
 * ■ 割り込み
 * encoder_update() は 4kHz の処理の割り込み(sys/scheduler.c)から呼ぶ。読んだ値は volatile の変数に入れ、
 * メインの処理は get の関数で読む。HAL_SPI_TransmitReceive は、3 バイトを送り終わるまで待つ(7.5MHz で約 3.2µs)。
 * 1 回の encoder_update() で 4 回やり取りするので、全部で約 20µs かかる。
 */
#include "drv/encoder.h"

#include <stdio.h>

#include "drv/timebase.h"
#include "main.h"
#include "spi.h"

/* 前に進むと角度が増えるなら 1、減るなら -1(仮。実機で、前に転がして total が増えるかを確かめる) */
#define ENCODER_LEFT_SIGN  -1  /* 左 */
#define ENCODER_RIGHT_SIGN 1   /* 右 */

#define ADDRESS_NOP      0x0000   /* 何もしない */
#define ADDRESS_ERRFL    0x0001   /* エラーの中身(読むと 0 に戻る) */
#define ADDRESS_ANGLECOM 0x3FFF   /* 角度(回っているときの遅れを直したもの) */
#define TOTAL_PER_RAW    4        /* 14 ビットの角度 1 つを、1 回転 65536 の数え方にするときにかける数(65536 ÷ 16384) */
#define HALF_REV_RAW     8192     /* 半回転(14 ビットの角度で) */
#define SPI_TIMEOUT_MS   2        /* SPI のやり取りを待つ上限 [ms]。1 だと、1ms の区切りをまたいだだけで失敗になる(drv/imu.c と同じ) */
#define SPI1_PRESCALER   SPI_BAUDRATEPRESCALER_16  /* SPI の時計 120MHz ÷ 16 = 7.5MHz(AS5147U は 10MHz まで) */

/* 1 回のやり取りで受け取ったもの */
typedef struct {
  bool crc_ok;      /* CRC が合っていたら true */
  bool warning;     /* 警告の印 */
  bool error;       /* エラーの印 */
  uint16_t data;    /* 中身(14 ビット) */
} frame_t;

/* 割り込みの中で書き換える値(volatile の理由は sys/scheduler.c の先頭のコメント) */
static volatile uint16_t s_left_angle = 0;   /* 読んだままの角度(14 ビット) */
static volatile uint16_t s_right_angle = 0;
static volatile int32_t s_left_total = 0;    /* 回った量(1 回転 65536) */
static volatile int32_t s_right_total = 0;
static volatile uint32_t s_left_error_count = 0;
static volatile uint32_t s_right_error_count = 0;
static volatile uint32_t s_left_warning_count = 0;
static volatile uint32_t s_right_warning_count = 0;
static volatile uint16_t s_last_error_flags = 0;  /* 最後に読んだエラーの中身(ERRFL) */
static volatile bool s_paused = false;       /* true のあいだは encoder_update() が読まない(モード6 No.5 で読むとき) */

/* 左(right = false)・右(right = true)の CS を Low(話す)・High(話さない)にする */
static void set_cs(bool right, bool talk)
{
  GPIO_PinState state = GPIO_PIN_SET;
  if (talk) {
    state = GPIO_PIN_RESET;
  }
  if (right) {
    HAL_GPIO_WritePin(ENC_R_CS_GPIO_Port, ENC_R_CS_Pin, state);
  } else {
    HAL_GPIO_WritePin(ENC_L_CS_GPIO_Port, ENC_L_CS_Pin, state);
  }
}

/* 1〜2µs 待つ。AS5147U は、CS を Low にしてからクロックを始めるまで、また、同じ IC とのやり取りのあいだに
 * CS を High にしておく時間を、どちらも 350ns 以上とる決まり(データシートの図 6 の tL・tCSn) */
static void wait_short(void)
{
  uint32_t start_us = timebase_get_us();
  while (timebase_get_us() - start_us < 2) {
  }
}

/* CRC(AS5147U の決まり: 多項式 0x1D、初めの値 0xC4、上のビットから、最後に 0xFF と排他的論理和。データシートの表 22)を計算する。
 * ここだけはビット演算を使う(CRC は「1 ビットずつ、ずらしながら排他的論理和(^)をとる」計算なので、ほかの書き方がない)。
 *   1. 1 バイトずつ、今の CRC と排他的論理和(^)をとる
 *   2. 8 回くり返す: いちばん上のビット(0x80)が 1 なら、左に 1 つずらして 0x1D と ^、0 ならずらすだけ
 *   3. 最後に 0xFF と ^ をとる(全部のビットを反対にする) */
static uint8_t crc8(const uint8_t data[], int length)
{
  uint8_t crc = 0xC4;
  for (int i = 0; i < length; i++) {
    crc = crc ^ data[i];
    for (int bit = 0; bit < 8; bit++) {
      if ((crc & 0x80) != 0) {
        crc = (uint8_t)((crc << 1) ^ 0x1D);
      } else {
        crc = (uint8_t)(crc << 1);
      }
    }
  }
  return (uint8_t)(crc ^ 0xFF);
}

/* 1 回やり取りする: 番地 address を読む命令を送り、前の命令の答えを受け取る。
 * 送る 16 ビットは「0」「読む = 1」「番地 14 ビット」なので、上の 1 バイト = 64(読むの印)+ 番地 ÷ 256、
 * 下の 1 バイト = 番地を 256 で割った余り */
static frame_t exchange_frame(bool right, uint16_t address)
{
  uint8_t send[3] = {0, 0, 0};
  uint8_t receive[3] = {0, 0, 0};
  frame_t frame = {false, false, false, 0};

  send[0] = (uint8_t)(64 + address / 256);
  send[1] = (uint8_t)(address - (address / 256) * 256);
  send[2] = crc8(send, 2);

  set_cs(right, true);
  wait_short();
  HAL_StatusTypeDef result = HAL_SPI_TransmitReceive(&hspi1, send, receive, 3, SPI_TIMEOUT_MS);
  set_cs(right, false);
  if (result != HAL_OK) {
    return frame;  /* crc_ok = false のまま返す */
  }

  /* 受け取った 1 バイト目: いちばん上のビット(128)が警告、次のビット(64)がエラー、下の 6 ビットが中身の上の 6 ビット */
  int top_bits = receive[0] / 64;          /* 上の 2 ビット(0〜3) */
  frame.warning = (top_bits / 2) == 1;
  frame.error = (top_bits - (top_bits / 2) * 2) == 1;
  frame.data = (uint16_t)((receive[0] - top_bits * 64) * 256 + receive[1]);
  frame.crc_ok = crc8(receive, 2) == receive[2];
  return frame;
}

/* エラーの中身(ERRFL)を読んで覚えておく。ERRFL は読むと 0 に戻るので、エラーの印も消える。
 * 同じ IC と続けてやり取りするので、あいだで少し待つ */
static void read_and_clear_error(bool right)
{
  wait_short();
  exchange_frame(right, ADDRESS_ERRFL);                    /* ERRFL を頼む */
  wait_short();
  frame_t frame = exchange_frame(right, ADDRESS_NOP);      /* 答えを受け取る */
  if (frame.crc_ok) {
    s_last_error_flags = frame.data;
  }
}

/* 2 回目のやり取りで受け取った角度の答え frame を確かめる。使えるなら true を返して *angle に入れる。
 * 警告・エラーの回数もここで数える */
static bool check_angle_frame(bool right, frame_t frame, uint16_t *angle)
{
  if (frame.warning) {
    if (right) {
      s_right_warning_count = s_right_warning_count + 1;
    } else {
      s_left_warning_count = s_left_warning_count + 1;
    }
  }
  if (!frame.crc_ok || frame.error) {
    if (right) {
      s_right_error_count = s_right_error_count + 1;
    } else {
      s_left_error_count = s_left_error_count + 1;
    }
    if (frame.error) {
      read_and_clear_error(right);
    }
    return false;
  }
  *angle = frame.data;
  return true;
}

/* 前の角度から今の角度への変化(14 ビットの数)。0 と 16383 の境目をまたいだときは、近い向きに直す */
static int32_t angle_change(uint16_t last_angle, uint16_t now_angle)
{
  int32_t change = (int32_t)now_angle - (int32_t)last_angle;
  if (change > HALF_REV_RAW) {
    change = change - ENCODER_RAW_PER_REV;   /* 例: 10 → 16380 は、+16370 ではなく -14 */
  }
  if (change < -HALF_REV_RAW) {
    change = change + ENCODER_RAW_PER_REV;   /* 例: 16380 → 10 は、-16370 ではなく +14 */
  }
  return change;
}

/* SPI1 を AS5147U に合わせる(先頭のコメントの「SPI1 の設定を直す」)。
 *   1. HAL_SPI_DeInit で SPI1 を止める
 *   2. hspi1 の設定のうち、クロックの形(モード 1 = 休みが Low・2 つ目の辺で読む)と速さを書き換える
 *   3. HAL_SPI_Init でやり直す(ほかの設定は Core/Src/spi.c のまま)
 *   4. SPI1 を動かしておく。HAL は最初のやり取りのときに SPI を動かし始めるので、それまでクロックの線の
 *      高さが決まっておらず、最初のやり取りがずれることがある(ToraNeko の IMU で 2026-10-22 に起きた) */
static void setup_spi(void)
{
  HAL_SPI_DeInit(&hspi1);
  hspi1.Init.CLKPolarity = SPI_POLARITY_LOW;
  hspi1.Init.CLKPhase = SPI_PHASE_2EDGE;
  hspi1.Init.BaudRatePrescaler = SPI1_PRESCALER;
  if (HAL_SPI_Init(&hspi1) != HAL_OK) {
    printf("Encoder SPI1 init NG\r\n");
  }
  __HAL_SPI_ENABLE(&hspi1);
}

/* 起動のときに、左右の角度を 1 回ずつ読んで表示する(つながっているか・CRC が合っているかを見るため。
 * 合わないときは、受け取った生の値も出す) */
static void print_first_angle(bool right, volatile uint16_t *angle)
{
  const char *name = "L";
  if (right) {
    name = "R";
  }
  exchange_frame(right, ADDRESS_ANGLECOM);
  wait_short();
  frame_t frame = exchange_frame(right, ADDRESS_NOP);
  if (frame.crc_ok && !frame.error) {
    *angle = frame.data;
    printf("Encoder %s OK (angle %u, warning %u)\r\n", name, frame.data, frame.warning);
  } else {
    printf("Encoder %s NG (crc_ok %u, error %u, warning %u, data %u)\r\n",
           name, frame.crc_ok, frame.error, frame.warning, frame.data);
    if (frame.error) {
      read_and_clear_error(right);
      printf("Encoder %s ERRFL 0x%04X\r\n", name, s_last_error_flags);
    }
  }
}

/* 起動時に 1 回だけ呼ぶ。SPI1 を AS5147U に合わせ、今の角度を読んで、ここを 0 として数え始める */
void encoder_init(void)
{
  setup_spi();
  set_cs(false, false);
  set_cs(true, false);
  print_first_angle(false, &s_left_angle);
  print_first_angle(true, &s_right_angle);
  s_left_total = 0;
  s_right_total = 0;
}

/* 4kHz の処理ごとに呼ぶ。左右の角度を読み、前の回からの変化を回った量に足す。エラーのときは、その回は足さない */
void encoder_update(void)
{
  if (s_paused) {
    return;
  }
  /* 1 回目: 左右に角度を頼む。2 回目: 何もしない命令を送って、角度の答えを受け取る(先頭のコメント) */
  exchange_frame(false, ADDRESS_ANGLECOM);
  exchange_frame(true, ADDRESS_ANGLECOM);
  frame_t left_frame = exchange_frame(false, ADDRESS_NOP);
  frame_t right_frame = exchange_frame(true, ADDRESS_NOP);

  uint16_t angle = 0;
  if (check_angle_frame(false, left_frame, &angle)) {
    int32_t change = ENCODER_LEFT_SIGN * angle_change(s_left_angle, angle);
    s_left_total = s_left_total + change * TOTAL_PER_RAW;
    s_left_angle = angle;
  }
  if (check_angle_frame(true, right_frame, &angle)) {
    int32_t change = ENCODER_RIGHT_SIGN * angle_change(s_right_angle, angle);
    s_right_total = s_right_total + change * TOTAL_PER_RAW;
    s_right_angle = angle;
  }
}

/* 電源を入れてから、左のタイヤが回った量 [カウント](前に進む向きが +) */
int32_t encoder_get_left_total(void)
{
  return s_left_total;
}

/* 電源を入れてから、右のタイヤが回った量 [カウント](前に進む向きが +) */
int32_t encoder_get_right_total(void)
{
  return s_right_total;
}

/* 左の今の角度(0〜16383。読んだまま) */
uint16_t encoder_get_left_angle(void)
{
  return s_left_angle;
}

/* 右の今の角度(0〜16383。読んだまま) */
uint16_t encoder_get_right_angle(void)
{
  return s_right_angle;
}

uint32_t encoder_get_left_error_count(void)
{
  return s_left_error_count;
}

uint32_t encoder_get_right_error_count(void)
{
  return s_right_error_count;
}

uint32_t encoder_get_left_warning_count(void)
{
  return s_left_warning_count;
}

uint32_t encoder_get_right_warning_count(void)
{
  return s_right_warning_count;
}

/* 最後に読んだエラーの中身(ERRFL)。2 = 磁界が半分より弱い(MagHalf)、1 = AGC が端まで行った、
 * 64 = CRC が合わない、32 = 命令がおかしい、16 = やり取りの長さがおかしい(データシートの表 24) */
uint16_t encoder_get_last_error_flags(void)
{
  return s_last_error_flags;
}

/* true のあいだは、4kHz の処理で角度を読まない(モード6 No.5 でレジスタを読むとき) */
void encoder_set_paused(bool paused)
{
  s_paused = paused;
}

/* レジスタを 1 つ読む(番地 address、中身 14 ビットを *value に)。CRC が合っていて、エラーの印がなければ true。
 * encoder_set_paused(true) のあいだに呼ぶ(4kHz の処理と SPI を取り合わないように) */
bool encoder_read_register(bool right, uint16_t address, uint16_t *value)
{
  exchange_frame(right, address);
  wait_short();
  frame_t frame = exchange_frame(right, ADDRESS_NOP);
  wait_short();
  *value = frame.data;
  if (!frame.crc_ok || frame.error) {
    return false;
  }
  return true;
}
