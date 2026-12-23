/*
 * encoder_check.h
 * エンコーダ(AS5147U)の磁界を見る(モード6 No.5。MODES.md)。中身は encoder_check.c
 * 2026-12-12 に、MT6835 の校正(encoder_cal)から替えた
 */
#ifndef SYS_ENCODER_CHECK_H
#define SYS_ENCODER_CHECK_H

void encoder_check_run(void);

#endif /* SYS_ENCODER_CHECK_H */
