# viewer — KOGUMA MK4 ビューア(ログを見る・コマンドを送る・書き込む)

`viewer.html` 1 つだけで動きます(2026-11-28)。KOGUMA(`KOGUMA.MkIIl` の `tools/viewer.html`)のビューアに、MK4 のログと無線・書き込みを足しました。
ログの決まりは [../../docs/log.md](../../docs/log.md)、無線と書き込みの決まりは [../../docs/ble.md](../../docs/ble.md) の 3〜6 章。

## 開き方

1. `viewer.html` を **Chrome か Edge** で開く(ファイルをブラウザにドラッグする。Firefox・Safari は有線も無線も使えない)
2. 上の「有線で接続」(STLINK の仮想 COM ポートを選ぶ)か「無線で接続」(`KOGUMA-MK4` を選ぶ)を押す
3. 右上に「接続中 …」と出れば成功

## できること

| 場所 | すること |
|---|---|
| 左の一覧 | 機体から届いたログ(`#BEGIN LOG …` 〜 `#END LOG`)が 1 つずつ並ぶ。押すとグラフが出る |
| 「ファイルを開く」 | 前に保存したログ(`.txt`)を読む |
| 「保存先フォルダ」 | 選ぶと、届いたログを 1 つずつファイルにして自動で保存する(`software/main-controller/logs/` を選ぶ) |
| 「メモ」の欄 | 書いたこと(例: `R 104mm`)を、次に届いたデータのファイル名(`…_sensor_R-104mm.txt`)と 1 行目(`# memo: R 104mm`)に入れる。壁までの距離の表を作るとき(`software/main-controller/tools/wall_table.py`)は、センサの名前(R・L・F・FL・FR)と距離を書く。測り終わったら消す(ToraNeko と同じ。2026-11-29) |
| 下のコマンドの欄 | 1 行打って Enter で機体に送る(`get log`、`log current` など。`docs/log.md` の 6 章) |
| 「書き込み」 | `.bin`(`build/Release/KOGUMA-Mk4.bin`)を選んで「書き込む」。ブートローダに入れて、4KB ずつ送り、CRC を確かめる(`tools/fw.py` と同じ手順) |

ログの種類ごとのグラフ:
- `run`・`tune`(走行ログ): 速度・加速度・角速度・角度・電流・duty・電池・壁センサ・壁の距離・壁の制御・動作 など
- `current`(電流のログ 20kHz): 電流の目標と測った値・duty・電池・車輪の速度
- `sensor`(壁センサの生の値): 消灯・点灯・順番 3 の値と、点灯 − 消灯
- `explore`(探索の判断): 区画ごとの壁・選んだ動き・計算の時間の表とグラフ

同じことをコマンドでするときは [../main-controller/tools/mouse.py](../main-controller/tools/mouse.py)(保存するファイルの名前も同じ)。有線では、ビューアと mouse.py で同じ COM ポートを同時には開けない。

## 書き込みがうまくいかないとき

- 有線で「返事がない」: 走るプログラムが壊れているか止まっている。機体の電源を入れ直して、10 秒の間にもう一度「書き込む」(ブートローダが待っている)
- 無線では、返事がなければ自動で `@flash` を送り、HY0020 がブートローダに入れる
- 途中で切れても、もう一度「書き込む」を押せば書き直せる(先頭の 1KB は最後に書くので、壊れたプログラムには飛ばない)

## 試験

`test/` に Playwright の試験があります。

- 見本のログ 4 種類(`make_sample.py` が作る)を描けるか。どれも確かめの数(crc)が合うか
- **本物のファームウェアの出力**(モード7 No.1 と同じ迷路 → 探索の判断 → 走行ログを、`test_output --samples` が本物のコードで作る。2026-11-29)を読めるか: 確かめの数が合うか、保存して読み直しても合うか、迷路に最短経路の線を描くか
- 行の頭に空白がある出力(調整の結果 RESULT)を、保存して読み直しても確かめの数が合うか
- にせの機体に書き込めるか(途中の行を 1 つ落とし、`@flash` を使わせる)

```bash
cd software/main-controller/test && make test_output && ./test_output --samples /tmp/sample_firmware.txt
```

```bash
cd software/viewer/test && OUT_DIR=/tmp python3 make_sample.py && OUT_DIR=/tmp node test.js
```

`本物の出力の確かめ: すべてよい`・`エラー: []`・「書けました」が出れば成功(だめなら、終わりのコードが 1)。画面の写真が `/tmp/v_*.png` にできます。**実機ではまだ試していない。**
