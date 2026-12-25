# logs

実機の出力(走行ログ・迷路・探索の判断・センサ値の記録・調整の結果)を、1 つずつファイルにして残しておくフォルダ(2026-11-29)。
コミットして push すれば、あとから記録をまとめて見比べられる。Claude も元のデータをそのまま読める。値を決めるときは、まずここを見る。
ToraNeko.Mk3 の `software/main-controller/logs/` と同じ使い方。

## 残し方

どちらでも、同じ名前(`日時_種類.txt`。例: `20261128-061247_log_run.txt`)で、このフォルダに保存される。

- **ビューア**(`../../viewer/viewer.html`): 「保存先フォルダ」でこのフォルダを選ぶと、届いたものが 1 つずつ自動で保存される(`../../viewer/README.md`)
- **mouse.py**(`../tools/mouse.py`): `log`・`explore`・`run`・`listen` で届いたものを、自動で保存する

壁までの距離の表を作るときは、置き方のメモを付けて保存する(`../tools/mouse.py` の `sensor`、またはビューアの「メモ」の欄。ファイルの 1 行目が `# memo: R 104mm` になり、名前は `…_sensor_R-104mm.txt`)。
`../tools/wall_table.py` がメモから距離を読む(`../BRINGUP.md` の 10 章の 4)。

## GitHub に送る

保存したファイルをコミットして push する。ターミナル(Git Bash など)で `git logs` と打つだけでよい
(`git pull` → `git add`(logs/ だけ)→ `git commit` → `git push` をまとめてする。中身は `../tools/push_logs.sh`)。

`git logs` は、最初に 1 回だけ、次の命令で作っておく(KOGUMA-Mk4 の中なら、どのフォルダで打ってもよい):

```bash
git config alias.logs '!bash software/main-controller/tools/push_logs.sh'
```

## データの種類

`#BEGIN 種類 …` 〜 `#END 種類 crc=… len=…` のかたまり。中身の列は [../../../docs/log.md](../../../docs/log.md)(走行ログなど)と
[../../../docs/ble.md](../../../docs/ble.md) の 4 章(`#END` の確かめの数)。

| 種類 | 中身 | 出すところ |
|---|---|---|
| `LOG` | 走行ログ(`run`・`tune`・`current`・`sensor`) | 走り終わり、`get log`、モード7 No.1 |
| `EXPLORE` | 探索の判断(区画ごとの壁・選んだ動き) | `get explore` |
| `MAZE` | 迷路と、最短走行の動きの並び | `get maze`、モード7 No.1 |
| `SENSOR` | センサ値の記録: 壁センサ 4 つを 1 秒測った平均・最小・最大と、今の表で直した距離 | モード5 No.2 のすぐあと、モード7 No.1 |
| `CENTER`・`WALLREF`・`FRONTREF` | 会場ごとの倍率合わせ・壁制御の目標・前壁合わせの目標 | モード7 No.2〜5 のすぐあと、モード7 No.1 |
| `RESULT` | 調整の動きの結果 | モード7 No.1 |
