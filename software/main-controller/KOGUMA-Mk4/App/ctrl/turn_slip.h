/*
 * turn_slip.h
 * ターンの途中の滑りで出口がずれる分を計算し、打ち消す前距離・後距離を出す(MK4 で足した。2026-11-30。中身は turn_slip.c)
 */
#ifndef CTRL_TURN_SLIP_H
#define CTRL_TURN_SLIP_H

/* 遅く入ったときの分を引くための表(turn_slip.c の「■ 遅く入ったターン」)。係数を TURN_SLIP_POINT_SCALES 倍したときの、足す分 */
#define TURN_SLIP_POINT_COUNT 4
typedef struct {
  float pre_mm[TURN_SLIP_POINT_COUNT];
  float post_mm[TURN_SLIP_POINT_COUNT];
} turn_slip_table_t;

void turn_slip_offsets(float angle_deg, float speed_mm_s, float max_omega_deg_s, float alpha_deg_s2,
                       float creep, float slip_rad_per_mm_s2, float *pre_mm, float *post_mm);
void turn_slip_make_table(float angle_deg, float speed_mm_s, float max_omega_deg_s, float alpha_deg_s2,
                          float creep, float slip_rad_per_mm_s2, turn_slip_table_t *table);
void turn_slip_from_table(const turn_slip_table_t *table, float ratio, float *pre_mm, float *post_mm);

#endif /* CTRL_TURN_SLIP_H */
