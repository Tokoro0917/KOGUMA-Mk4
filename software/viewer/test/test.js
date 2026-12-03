// ビューアの試験(Playwright)。使い方は ../README.md の「試験」
// ビューアの試験(Playwright): 見本のログを読ませて描けるか、にせの機体(ブートローダと同じ動き)で書き込めるか
// 本物のファームウェアの出力(test_output --samples で作る sample_firmware.txt)があれば、それも読んで確かめる(2026-11-29)
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const OUT = process.env.OUT_DIR || '/tmp';                                      // 見本のファイルと、画面の写真を置く所
const VIEWER = 'file://' + path.resolve(__dirname, '..', 'viewer.html');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1300, height: 1000 } });
  const errs = [];
  p.on('pageerror', (e) => errs.push(e.message));
  p.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });
  await p.goto(VIEWER);
  await p.setInputFiles('#fOpen', OUT + '/sample_mk4.txt');
  await p.waitForTimeout(800);
  console.log('一覧:', await p.$$eval('#list .blk .t', (es) => es.map((e) => e.textContent)));
  const names = ['explore', 'sensor', 'current', 'run'];
  for (let k = 0; k < 4; k++) {
    await (await p.$$('#list .blk'))[k].click();
    await p.waitForTimeout(400);
    await p.screenshot({ path: `${OUT}/v_${names[k]}.png` });
    console.log(names[k], 'グラフ', await p.$$eval('canvas', (c) => c.length), '題', await p.$eval('#view h2', (h) => h.textContent));
  }
  const problems = [];
  // make_sample.py の見本も、確かめの数がどれも合うか
  const sampleCrc = await p.evaluate(() => blocks.map((b) => b.crcOk));
  if (!sampleCrc.every((ok) => ok === true)) problems.push(`make_sample.py の見本の確かめの数: ${JSON.stringify(sampleCrc)}`);
  // 本物のファームウェアの出力(モード7 No.1 と同じ output_all()。迷路 → 探索の判断 → 走行ログ)を読む
  const fwSample = OUT + '/sample_firmware.txt';
  if (fs.existsSync(fwSample)) {
    const before = await p.evaluate(() => blocks.length);
    await p.setInputFiles('#fOpen', fwSample);
    await p.waitForTimeout(800);
    const got = await p.evaluate((n) => blocks.slice(n).map((b) => {
      // 保存する文字(b.raw)を、もう一度読んでも確かめの数が合うか(ファイルに保存して開き直したのと同じ)
      const again = [];
      const q = new Parser(() => {}, (x) => again.push(x));
      q.feed(b.raw); q.flush();
      return { type: b.type, crcOk: b.crcOk, againOk: again.length === 1 && again[0].crcOk };
    }), before);
    console.log('本物の出力:', JSON.stringify(got));
    for (const t of ['MAZE', 'EXPLORE', 'LOG']) {
      const b = got.find((x) => x.type === t);
      if (!b) problems.push(`${t} が読めない`);
      else if (b.crcOk !== true) problems.push(`${t} の確かめの数が合わない`);
      else if (b.againOk !== true) problems.push(`${t} を保存して読み直すと、確かめの数が合わない`);
    }
    // 迷路を選ぶと、最短経路の線を描くか(DIJK_CELLS を読む)
    await p.evaluate(() => select(blocks.filter((b) => b.type === 'MAZE').pop()));
    await p.waitForTimeout(400);
    await p.screenshot({ path: `${OUT}/v_maze.png` });
    const mazeText = await p.$eval('#view', (e) => e.textContent);
    if (!mazeText.includes('青の線')) problems.push('迷路に最短経路の線が描かれない(「最短経路はない」と出る)');
  } else {
    console.log(`(${fwSample} がないので、本物の出力の確かめはしない。../README.md の「試験」)`);
  }
  // 行の頭に空白がある出力(調整の結果 RESULT。sys/adjust.c)も、保存して読み直したときに確かめの数が合うか
  const resultOk = await p.evaluate(() => {
    const body = ['Straight: target 574.0 mm', '  front 1: 3.2 mm', '    FL 3243.9'];
    const bytes = new TextEncoder().encode(body.map((l) => l + '\n').join(''));
    const text = '#BEGIN RESULT\r\n' + body.map((l) => l + '\r\n').join('') + `#END RESULT crc=${crc32(bytes).toString(16).padStart(8, '0')} len=${bytes.length}\r\n`;
    const first = [];
    new Parser(() => {}, (x) => first.push(x)).feed(text);
    const again = [];
    new Parser(() => {}, (x) => again.push(x)).feed(first[0].raw);
    return first[0].crcOk === true && again[0].crcOk === true;
  });
  if (!resultOk) problems.push('行の頭に空白がある RESULT を保存して読み直すと、確かめの数が合わない');
  // メモ(壁までの距離の表を作るとき): 欄に書いてから届いたセンサ値の記録は、名前と 1 行目にメモが入り、開き直しても読める
  const memoResult = await p.evaluate(() => {
    $('memo').value = 'R 104mm';
    const body = ['sensor,average,min,max,mm', 'FL,3243.9,3239,3249,84.0', 'L,1490.0,1484,1497,84.0', 'R,952.0,946,958,84.0', 'FR,3240.2,3234,3248,84.0'];
    const bytes = new TextEncoder().encode(body.map((l) => l + '\n').join(''));
    serialParser.feed('#BEGIN SENSOR n=1000\r\n' + body.map((l) => l + '\r\n').join('') + `#END SENSOR crc=${crc32(bytes).toString(16).padStart(8, '0')} len=${bytes.length}\r\n`);
    $('memo').value = '';
    const b = blocks[blocks.length - 1];
    const again = [];
    new Parser(() => {}, (x) => again.push(x)).feed(b.raw);
    return { name: fileName(b), first: b.raw.split('\n')[0], crcOk: b.crcOk, againMemo: again.length ? again[0].memo : null, againCrc: again.length ? again[0].crcOk : null };
  });
  await p.waitForTimeout(600);	// 届いた記録をビューアが選んで描き終わるのを待つ(このあとの書き込みの画面を、上書きされないように)
  console.log('メモ:', JSON.stringify(memoResult));
  if (!memoResult.name.endsWith('_sensor_R-104mm.txt')) problems.push('メモがファイル名に入らない: ' + memoResult.name);
  if (memoResult.first !== '# memo: R 104mm') problems.push('メモがファイルの 1 行目に入らない');
  if (memoResult.againMemo !== 'R 104mm' || memoResult.againCrc !== true) problems.push('メモ付きのファイルを開き直すと、メモか確かめの数が読めない');
  console.log('本物の出力の確かめ:', problems.length ? problems : 'すべてよい');
  if (problems.length) process.exitCode = 1;

  // 書き込み: にせの機体をつなぐ。30 行目を落とす(送り直しを試す)。
  //   appReboots が false: 走るプログラムのふり(返事なし)で、@flash を使わせる
  //   appReboots が true: 走るプログラムが fw begin を受けて「#REBOOT bootloader」を返してリセットし、ブートローダが
  //     「#BOOT ready」を出す(本物の sys/cmd.c と同じ)。2 つの行を同じかたまりで届ける(取りこぼしやすい形。2026-11-29)
  //   dropFirstAck が true: 最初の「#OK fw <位置>」を届けない(返事が消えたとき。ビューアは送り直し、ブートローダは
  //     送り直された組にもう一度返事をする。本物の boot_lines.c・tools/fake_mouse.py と同じ。2026-11-29)
  async function fwWrite(appReboots, dropFirstAck) {
    await p.evaluate(([appReboots, dropFirstAck]) => {
      const img = new Uint8Array(1 << 19).fill(0xFF);
      let len = 0, crc = 0, until = 0, inBoot = false, count = 0, gapRep = -1, ackDropped = false;
      const reply = (t) => setTimeout(() => serialParser.feed(t + '\n'), 2);
      link = {
        kind: 'ble',
        send: async (text) => {
          for (const line of text.split('\n')) {
            if (!line) continue;
            count++;
            if (count === 30) continue;
            if (!inBoot) {
              if (line === '@flash') { inBoot = true; reply('#BOOT ready'); }
              if (appReboots && line.startsWith('fw begin ')) { inBoot = true; reply('#REBOOT bootloader\r\n#BOOT ready'); }
              continue;
            }
            if (line.startsWith('fw begin ')) {
              const a = line.split(' '); len = +a[2]; crc = parseInt(a[3], 16); until = 0; gapRep = -1; reply('#OK fw begin');
            } else if (line === 'fw end') {
              const ok = crc32(img.subarray(0, len)) === crc;
              reply(ok ? '#OK fw end' : '#ERR fw crc');
              if (ok) setTimeout(() => reply('#STATUS state=idle'), 20);
            } else if (line.startsWith('fw ')) {
              const a = line.split(' '); const off = +a[1];
              const d = Uint8Array.from(atob(a[2]), (c) => c.charCodeAt(0));
              if (off > until) { if (gapRep !== until) { gapRep = until; reply('#ERR fw gap ' + until); } continue; }
              img.set(d, off);
              if (off + d.length > until) until = off + d.length;
              // 4KB の区切りを越える行か最後の行で、そこまで途切れずに書けていれば返す(送り直された行にも返す。本物と同じ)
              const end = off + d.length;
              if ((Math.floor(end / 4096) > Math.floor(off / 4096) || end === len) && end <= until) {
                if (dropFirstAck && !ackDropped) { ackDropped = true; continue; }	// この返事は消えたことにする
                reply('#OK fw ' + end);
              }
            }
          }
        },
      };
      connectedUI('接続中 にせの機体');
    }, [appReboots, dropFirstAck]);
    const start = Date.now();
    await p.click('#bFwWrite');
    await p.waitForFunction(() => fw.busy, null, { timeout: 5000 }).catch(() => {});
    await p.waitForFunction(() => !fw.busy, null, { timeout: 60000 });
    return { log: await p.evaluate(() => fw.log), seconds: (Date.now() - start) / 1000 };
  }
  await p.click('#bFw');
  await p.waitForTimeout(200);
  await p.setInputFiles('input[type=file][accept=".bin"]', OUT + '/app.bin');
  await p.waitForTimeout(300);
  const first = await fwWrite(false, false);
  console.log(first.log.join('\n'));
  await p.screenshot({ path: OUT + '/v_fw.png' });
  if (!first.log.some((l) => l.includes('書けました'))) { console.log('失敗: 書き込みが終わらない(@flash)'); process.exitCode = 1; }
  const second = await fwWrite(true, false);
  console.log(second.log.join('\n'));
  console.log(`走るプログラムがリセットしてブートローダへ移るときの書き込み: ${second.seconds.toFixed(1)} 秒`);
  if (!second.log.some((l) => l.includes('書けました'))) { console.log('失敗: 書き込みが終わらない(#REBOOT のあと)'); process.exitCode = 1; }
  if (second.seconds > 6) { console.log('失敗: #REBOOT のあと、来ない返事を待っている(6 秒を超えた)'); process.exitCode = 1; }
  const third = await fwWrite(true, true);
  console.log(third.log.join('\n'));
  if (!third.log.some((l) => l.includes('書けました'))) { console.log('失敗: 書き込みが終わらない(返事が 1 つ消えたとき)'); process.exitCode = 1; }
  if (!third.log.some((l) => l.includes('送り直し'))) { console.log('失敗: 返事が消えたのに、送り直していない'); process.exitCode = 1; }
  console.log('エラー:', errs);
  if (errs.length) process.exitCode = 1;	// ページのエラー(JavaScript の例外など)があれば失敗(CI で気づくため)
  await b.close();
})();
