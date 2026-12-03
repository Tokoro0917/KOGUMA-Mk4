/*
 * battery_guard.h
 * 電池が少ないまま置かれたときの守り。中身は battery_guard.c
 */
#ifndef SYS_BATTERY_GUARD_H
#define SYS_BATTERY_GUARD_H

/* 止まっているあいだ(ui_wait_ms)にくり返し呼ぶ。電池が少ないまま BATTERY_SLEEP_AFTER_MS たったら、マイコンを止める */
void battery_guard_update(void);
/* ブザーを beep_count 回鳴らして、マイコンを止める。戻らない */
void battery_guard_sleep(int beep_count);

#endif /* SYS_BATTERY_GUARD_H */
