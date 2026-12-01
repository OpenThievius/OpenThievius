// SPDX-License-Identifier: AGPL-3.0-or-later
#pragma once

#ifdef __cplusplus
extern "C" {
#endif

typedef void (*OpenRacNativeAlarmHandler)(int alarm_id, unsigned short ticks,
                                          int argument);

int openrac_native_schedule_alarm(unsigned int ticks,
                                  OpenRacNativeAlarmHandler handler,
                                  int argument);

#ifdef __cplusplus
}
#endif
