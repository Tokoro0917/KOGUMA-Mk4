# 機体の絵(three.js で描く)

2026-12-29 に、モーターマウント t24v16 を入れた機体の絵 `../vehicle_t24v16.png` をこれで描いた。

1. リポジトリの一番上で `python3 mechanical/order_t24/render3d/dump.py`(`../` の STEP を三角形にして `parts.json` に書く。_R の部品は y を反転して左にも置く)
2. `cd mechanical/order_t24/render3d && npm install three@0.160`(`node_modules/` と `parts.json` は大きいので git に入れない)
3. `node shoot.js page_tpl.html views1.json ../vehicle_t24v16.png`(Playwright の Chromium で描いて保存する。見る向きは `views1.json`、`clipY` はその y より外を切って見せる)
