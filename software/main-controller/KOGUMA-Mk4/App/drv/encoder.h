/*
 * encoder.h
 * タイヤの回転の読み取り(AS5147U × 2、SPI1)。ToraNeko.Mk3 の App/drv/encoder.h(AS5047P)から。
 * 2026-11-28 に MT6835 にしたが、在庫がないので 2026-12-12 に AS5147U に替えた
 *
 * AS5147U は、タイヤの軸の端に付けた磁石の向き(角度)を 0〜16383(14 ビット)の数で返す。
 * 磁石はタイヤの軸に付いているので、タイヤ 1 回転 = 16384。
 * 回った量(total)は、MT6835 のときと同じ 1 回転 = 65536 カウントの数え方にする(角度の 1 つ = 4 カウント)。
 * こうしておくと、total を使う側(ctrl/odometry.c など)は変えなくてよい
 * (1 カウント = 24mm × π ÷ 65536 ≒ 0.0012mm。int32_t で約 2.4km まで数えられる)。
 *
 * 4kHz の処理(0.25ms)ごとに encoder_update() で角度を読み、前の回からの差を足していく。
 * 0.25ms のあいだにタイヤが半回転以上回ることはない(約 150m/s 未満)ので、
 * 差が半回転より大きく見えたら、0 と最大の境目をまたいだと考えて直す。
 */
#ifndef DRV_ENCODER_H
#define DRV_ENCODER_H

#include <stdbool.h>
#include <stdint.h>

#define ENCODER_COUNT_PER_REV 65536    /* タイヤ 1 回転のカウント数(total の数え方) */
#define ENCODER_RAW_PER_REV 16384      /* AS5147U が返す角度の 1 回転(2 の 14 乗) */

void encoder_init(void);
void encoder_update(void);

/* 電源を入れてから、左・右のタイヤが回った量 [カウント](1 回転 = 65536)。
 * 機体が前に進む向きに回すと増え、後ろに進む向きに回すと減る。モード選択(sys/ui.c)でも使う */
int32_t encoder_get_left_total(void);
int32_t encoder_get_right_total(void);

/* 今の角度(0〜16383)。読んだままの角度。動作確認用 */
uint16_t encoder_get_left_angle(void);
uint16_t encoder_get_right_angle(void);

/* 読み取りのエラー(CRC が合わない・エラーの印)と警告の印の回数(電源を入れてから)、最後に読んだエラーの中身(ERRFL) */
uint32_t encoder_get_left_error_count(void);
uint32_t encoder_get_right_error_count(void);
uint32_t encoder_get_left_warning_count(void);
uint32_t encoder_get_right_warning_count(void);
uint16_t encoder_get_last_error_flags(void);

/* モード6 No.5(sys/encoder_check.c)で使うもの。encoder_set_paused(true) のあいだは encoder_update() が読まないので、
 * そのあいだにレジスタを読む */
void encoder_set_paused(bool paused);
bool encoder_read_register(bool right, uint16_t address, uint16_t *value);

#endif /* DRV_ENCODER_H */
