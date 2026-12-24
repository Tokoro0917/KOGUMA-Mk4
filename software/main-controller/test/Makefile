# App/ の PC 上でのテスト
#   make        ビルドしてテストを実行する
#   make clean  ビルドしたものを消す
#
#   test_maze  迷路（App/maze/）と探索走行（App/sys/explore.c）、最短走行の大回り・斜め（App/sys/shortest.c）
#   test_mode  モード選択と操作（App/sys/mode.c、ui.c、goal.c）
#   test_output  出力と走行ログ（App/sys/output.c、log.c）。./test_output --dump ファイル で実機の出力を確かめる
#   test_flash  迷路とゴールの位置の保存（App/sys/flash.c）。Flash は仮の配列
#   test_trajectory  目標の速さを作る処理（App/ctrl/trajectory.c）
#   test_wall_dist  壁センサの値を距離 [mm] に直す処理（App/ctrl/wall_dist.c）
#   test_turn  最短走行のターンが決めた位置で終わるか（App/config/turn_params.h）。./test_turn --calc で値を計算する。./test_turn --slip で空回りの式を調べる。make turn_slip_table で tools/turn_slip_table.py を作り直す
#   test_control  制御のフェイルセーフの見つけ方と、吸引中の摩擦の分の電流、斜めの補正、向きを戻す、目標の向き(App/ctrl/control.c。センサ・モーターは仮)
#   test_current  電流の制御(App/ctrl/current_ctrl.c)。モーターは PC の上の式(MK4 で足した)
#   test_cmd  コマンドと、コマンドで変える値・保存(App/sys/cmd.c、params.c。MK4 で足した)
#   test_battery_guard  電池が少ないまま置かれたときの守り(App/sys/battery_guard.c。2026-12-03)
#   test_venue  会場で合わせるもの(App/sys/venue.c。モード7 No.2〜5。Flash・壁センサは仮。2026-12-25)
#   test_uart  本物の App/drv/uart.c(送信待ち、#END の確かめの数、XON・XOFF、stop)。HAL は stub/usart.h の代わり
#   sim_control  制御のシミュレーション(control.c・current_ctrl.c・trajectory.c・odometry.c を、PC の上の機体のモデルで走らせる。
#                ./sim_control --slip でタイヤが滑る場面。./sim_control --csv /tmp/sim でグラフ用の CSV。係数のくらべは ../tools/sim_sweep.py、グラフは ../tools/sim_plot.py)
#   sim_maze  迷路を通しで走るシミュレーション(探索 → 最短走行を、run.c・explore.c・shortest.c・wall_ctrl.c も入れて、
#             迷路と壁センサのモデルの中で走らせる。./sim_maze --align で前壁合わせだけ。./sim_maze --csv /tmp/run で跡の CSV、絵は ../tools/sim_maze_plot.py)
#   test_wall_ctrl  壁の終わりの見分け（App/ctrl/wall_ctrl.c）、壁の終わり・柱の端（App/ctrl/side_edge.c）。壁センサは仮。
#                   ./test_wall_ctrl --replay ファイル… で、実機の走行ログから端を見つける
#   test_wall_table.py  壁までの距離の表を作る道具(../tools/wall_table.py)と、mouse.py の sensor の保存(Python)
#   check_bringup_commands.py  BRINGUP.md の PC の命令を、にせの機体で全部打ってみる(make では走らせない。pyserial がいる。CI の viewer-test で走る)

APP_DIR = ../KOGUMA-Mk4/App

CFLAGS = -std=c11 -Wall -Wextra -Werror -O2 -g -I$(APP_DIR)

# App/ のヘッダ全部。どれかを書き換えたら、全部のテストを作り直す（古いテストのまま通ってしまわないように）
APP_HEADERS = $(wildcard $(APP_DIR)/*/*.h)

MAZE_SOURCES = \
	$(APP_DIR)/maze/maze_map.c \
	$(APP_DIR)/maze/search.c \
	$(APP_DIR)/maze/path.c \
	$(APP_DIR)/sys/explore.c \
	$(APP_DIR)/sys/shortest.c \
	$(APP_DIR)/ctrl/trajectory.c

MODE_SOURCES = \
	$(APP_DIR)/sys/mode.c \
	$(APP_DIR)/sys/ui.c \
	$(APP_DIR)/sys/goal.c \
	$(APP_DIR)/maze/maze_map.c

OUTPUT_SOURCES = \
	$(APP_DIR)/sys/output.c \
	$(APP_DIR)/sys/log.c \
	$(APP_DIR)/maze/maze_map.c \
	$(APP_DIR)/maze/search.c \
	$(APP_DIR)/maze/path.c \
	$(APP_DIR)/maze/dijkstra.c

SIM_MAZE_SOURCES = \
	$(APP_DIR)/ctrl/control.c \
	$(APP_DIR)/ctrl/current_ctrl.c \
	$(APP_DIR)/ctrl/trajectory.c \
	$(APP_DIR)/ctrl/odometry.c \
	$(APP_DIR)/ctrl/run.c \
	$(APP_DIR)/ctrl/turn_slip.c \
	$(APP_DIR)/ctrl/wall_ctrl.c \
	$(APP_DIR)/ctrl/wall_dist.c \
	$(APP_DIR)/ctrl/side_edge.c \
	$(APP_DIR)/sys/explore.c \
	$(APP_DIR)/sys/shortest.c \
	$(APP_DIR)/maze/maze_map.c \
	$(APP_DIR)/maze/search.c \
	$(APP_DIR)/maze/path.c \
	$(APP_DIR)/maze/dijkstra.c

FLASH_SOURCES = \
	$(APP_DIR)/sys/flash.c \
	$(APP_DIR)/maze/maze_map.c

test: test_maze test_mode test_output test_flash test_trajectory test_wall_dist test_turn test_control test_wall_ctrl test_current test_cmd test_uart test_battery_guard test_venue sim_control sim_maze
	./test_mode
	./test_venue
	./test_battery_guard
	./sim_control
	./sim_control --slip
	./sim_control --slip --spin-guard
	./sim_maze
	./sim_maze --sensor-noise 0.1 --front-drift 1.02 0.98
	./sim_maze --sensor-noise 0.3 --sensor-scale 1.25
	./sim_maze --align
	./sim_maze --align --sensor-scale 0.9
	./sim_maze --align --sensor-scale 1.1
	./test_current
	./test_cmd
	./test_uart
	./test_trajectory
	./test_wall_dist
	./test_turn
	./test_turn --slip-table | diff -q - ../tools/turn_slip_table.py || (echo "tools/turn_slip_table.py が config/turn_params.h と合わない。make turn_slip_table で作り直す" && false)
	python3 ../tools/turn_slip.py --check
	./test_control
	./test_wall_ctrl
	./test_output
	./test_flash
	./test_maze
	python3 -B test_wall_table.py

# dijkstra.c は test_maze.c の中で #include している（テストで中の関数を使うため）
test_maze: test_maze.c $(MAZE_SOURCES) $(APP_DIR)/maze/dijkstra.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_maze.c $(MAZE_SOURCES) -lm

test_mode: test_mode.c $(MODE_SOURCES) $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_mode.c $(MODE_SOURCES)

test_output: test_output.c $(OUTPUT_SOURCES) $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_output.c $(OUTPUT_SOURCES) -lm

test_trajectory: test_trajectory.c $(APP_DIR)/ctrl/trajectory.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_trajectory.c $(APP_DIR)/ctrl/trajectory.c -lm

test_wall_dist: test_wall_dist.c $(APP_DIR)/ctrl/wall_dist.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_wall_dist.c $(APP_DIR)/ctrl/wall_dist.c -lm

# 2 つの滑りの表(tools/tune.py の fit が使う)を作り直す。config/turn_params.h を変えたら走らせる
turn_slip_table: test_turn
	./test_turn --slip-table > ../tools/turn_slip_table.py

test_turn: test_turn.c $(APP_DIR)/ctrl/trajectory.c $(APP_DIR)/ctrl/turn_slip.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_turn.c $(APP_DIR)/ctrl/trajectory.c $(APP_DIR)/ctrl/turn_slip.c -lm

test_control: test_control.c $(APP_DIR)/ctrl/control.c $(APP_DIR)/ctrl/trajectory.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_control.c $(APP_DIR)/ctrl/control.c $(APP_DIR)/ctrl/trajectory.c -lm

test_wall_ctrl: test_wall_ctrl.c $(APP_DIR)/ctrl/wall_ctrl.c $(APP_DIR)/ctrl/wall_dist.c $(APP_DIR)/ctrl/side_edge.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_wall_ctrl.c $(APP_DIR)/ctrl/wall_ctrl.c $(APP_DIR)/ctrl/wall_dist.c $(APP_DIR)/ctrl/side_edge.c -lm

test_flash: test_flash.c $(FLASH_SOURCES) $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_flash.c $(FLASH_SOURCES)

test_current: test_current.c $(APP_DIR)/ctrl/current_ctrl.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_current.c $(APP_DIR)/ctrl/current_ctrl.c -lm

test_cmd: test_cmd.c $(APP_DIR)/sys/cmd.c $(APP_DIR)/sys/params.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_cmd.c $(APP_DIR)/sys/cmd.c $(APP_DIR)/sys/params.c -lm

test_battery_guard: test_battery_guard.c $(APP_DIR)/sys/battery_guard.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_battery_guard.c $(APP_DIR)/sys/battery_guard.c

test_venue: test_venue.c $(APP_DIR)/sys/venue.c $(APP_DIR)/ctrl/wall_ctrl.c $(APP_DIR)/ctrl/wall_dist.c $(APP_DIR)/ctrl/side_edge.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ test_venue.c $(APP_DIR)/sys/venue.c $(APP_DIR)/ctrl/wall_ctrl.c $(APP_DIR)/ctrl/wall_dist.c $(APP_DIR)/ctrl/side_edge.c -lm

# 本物の drv/uart.c を、HAL の代わり(stub/usart.h)で動かす。-Istub を先に置き、uart.c の "usart.h" をこちらにする
test_uart: test_uart.c $(APP_DIR)/drv/uart.c stub/usart.h $(APP_HEADERS)
	$(CC) -std=c11 -Wall -Wextra -Werror -O2 -g -Istub -I$(APP_DIR) -o $@ test_uart.c $(APP_DIR)/drv/uart.c

sim_control: sim_control.c $(APP_DIR)/ctrl/control.c $(APP_DIR)/ctrl/current_ctrl.c $(APP_DIR)/ctrl/trajectory.c $(APP_DIR)/ctrl/odometry.c $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ sim_control.c $(APP_DIR)/ctrl/control.c $(APP_DIR)/ctrl/current_ctrl.c $(APP_DIR)/ctrl/trajectory.c $(APP_DIR)/ctrl/odometry.c -lm

sim_maze: sim_maze.c $(SIM_MAZE_SOURCES) $(APP_HEADERS)
	$(CC) $(CFLAGS) -o $@ sim_maze.c $(SIM_MAZE_SOURCES) -lm \
		-Wl,--wrap=run_fast_turn -Wl,--wrap=run_fast_straight -Wl,--wrap=run_fast_diag_straight

clean:
	rm -f test_uart sim_control sim_maze test_maze test_mode test_output test_flash test_trajectory test_wall_dist test_turn test_control test_wall_ctrl test_current test_cmd test_battery_guard test_venue

.PHONY: test clean
