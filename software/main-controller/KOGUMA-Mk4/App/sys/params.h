/*
 * params.h
 * コマンドで変えられる値の表と、Flash への保存(docs/software.md の 8.3、docs/ble.md の 4.2)。MK4 で足したもの
 *
 * 初めの値は表(params.c の s_params)に書いてある。BLE・UART の set <名前> <値> で RAM の値を変え、
 * save で Flash に書く。電源を入れたときに Flash から読む(params_load())。
 * 新しい値を足すときは、下の param_id_t に 1 つ足し、params.c の表に 1 行足す(名前・初めの値・下限・上限・説明)。
 */
#ifndef SYS_PARAMS_H
#define SYS_PARAMS_H

#include <stdbool.h>

/* 値の番号(params.c の表と同じ順) */
typedef enum {
  PARAM_BUZZER_MUTE = 0,      /* ブザーを鳴らさない(1)・鳴らす(0) */
  PARAM_CURRENT_LIMIT_MA,     /* 電流の目標の上限 [mA] */
  PARAM_LOG_DIV_MS,           /* 走行ログの間隔 [ms](0 なら、走り方ごとに決めた間隔) */
  PARAM_LINK_AUTO_SEND,       /* BLE でつながっていれば、走り終わりにログを送る(1)・送らない(0) */
  PARAM_CTRL_USE_ACCEL,       /* 速さのフィードバックに IMU の加速度と合わせた速さを使う(1)・エンコーダだけ(0) */
  PARAM_TURN_TEST_SET,        /* モード3(ターンの調整)で走らせるターンの組(1〜5。config/turn_params.h の TURN_TEST_TURN_SET の代わり) */
  PARAM_TURN_BIG90_PRE_MM,  /* 大回り 90° の前距離に足す分 [mm] */
  PARAM_TURN_BIG90_POST_MM, /* 大回り 90° の後距離に足す分 [mm] */
  PARAM_TURN_BIG180_PRE_MM,  /* 大回り 180° の前距離に足す分 [mm] */
  PARAM_TURN_BIG180_POST_MM, /* 大回り 180° の後距離に足す分 [mm] */
  PARAM_TURN_IN45_PRE_MM,  /* 斜め入り 45° の前距離に足す分 [mm] */
  PARAM_TURN_IN45_POST_MM, /* 斜め入り 45° の後距離に足す分 [mm] */
  PARAM_TURN_IN135_PRE_MM,  /* 斜め入り 135° の前距離に足す分 [mm] */
  PARAM_TURN_IN135_POST_MM, /* 斜め入り 135° の後距離に足す分 [mm] */
  PARAM_TURN_OUT45_PRE_MM,  /* 斜め出 45° の前距離に足す分 [mm] */
  PARAM_TURN_OUT45_POST_MM, /* 斜め出 45° の後距離に足す分 [mm] */
  PARAM_TURN_OUT135_PRE_MM,  /* 斜め出 135° の前距離に足す分 [mm] */
  PARAM_TURN_OUT135_POST_MM, /* 斜め出 135° の後距離に足す分 [mm] */
  PARAM_TURN_V90_PRE_MM,  /* V90° の前距離に足す分 [mm] */
  PARAM_TURN_V90_POST_MM, /* V90° の後距離に足す分 [mm] */
  PARAM_TURN_FIX_HEADING,  /* 大回り・斜めのターンを、迷路の向きでちょうど終わるように直す(1)・直さない(0)。ctrl/run.c の fast_turn() */
  PARAM_IMU_GYRO_SCALE,    /* ジャイロの倍率を直す値(読んだ角速度にかける。1.0 で直さない。BRINGUP.md の 7 章で測る) */
  PARAM_CTRL_HEADING_RESET,  /* 探索と最短走行で、両側の壁が続いたら基準の向きをリセットする(1)・しない(0)。ctrl/control.c */
  PARAM_SLIP_CREEP,       /* ターンの空回りの係数(ctrl/turn_slip.c。tools/tune.py fit が決める。0 なら直さない) */
  PARAM_SLIP_ANGLE,       /* ターンの横すべりの係数 [rad/(mm/s²)](同じ) */
  PARAM_CTRL_SPIN_GUARD,  /* タイヤの空転の抑えを入れる(1)・入れない(0)。ctrl/control.c */
  PARAM_COUNT                 /* 値の数(いちばん最後に置く) */
} param_id_t;

void params_init(void);
bool params_load(void);
bool params_save(void);
void params_apply(void);

float params_get(param_id_t id);
int params_find(const char *name);
const char *params_get_name(int index);
float params_get_by_index(int index);
bool params_set_by_index(int index, float value);
void params_print_all(void);

void params_backup(void);
void params_restore(void);

#endif /* SYS_PARAMS_H */
