# PC の用意(ビルド・書き込み・ログを見る)

KOGUMA MK4 のプログラムを作って機体に書き、ログを見るために、PC(Windows)へ入れるものを 1 つにまとめた手順です(2026-11-29)。
**上から順に入れて、各章の「確かめ」が通ってから次へ進んでください。**

これまで次の資料に分かれていた内容を、ここにまとめました。実機の立ち上げ(基板が届いた日にやること)は [BRINGUP.md](BRINGUP.md) です。

- [CUBEMX_SETUP.md](CUBEMX_SETUP.md) の 11 章(VS Code)
- [BRINGUP.md](BRINGUP.md) の 0 章(用意するもの)
- [../../docs/ble.md](../../docs/ble.md) の 6 章(無線・有線の書き込み、HY0020 の書き込み)
- [../ble/README.md](../ble/README.md)(BLE のプログラムのビルド)

## 0. 何を何に使うか

| 入れるもの | 使う所 | 必ず要るか |
|---|---|---|
| Git(GitHub Desktop でもよい) | リポジトリを手元に持ってくる | 要る |
| VS Code + 拡張「STM32Cube for Visual Studio Code」 | コードを書く、ビルド、STLINK で書き込み・デバッグ(最初のブートローダもこれで書ける) | 要る |
| Arm GNU Toolchain(arm-none-eabi-gcc、**11 以降**)、CMake(**3.22 以降**)、Ninja、STLINK のドライバ・`STM32_Programmer_CLI` | ビルドと STLINK の書き込み(VS Code の拡張が STM32CubeCLT として一緒に入れる) | 要る |
| STM32CubeProgrammer(画面のある書き込み器) | STLINK がつながらないときに、Target voltage や設定を画面で見て直す | **なくてもよい**(あると困ったときに便利) |
| Python 3 + `pyserial`・`bleak` | 有線・無線の書き込み(`tools/fw.py`)、シリアルを見る(`tools/mouse.py`) | 要る |
| Chrome か Edge | ビューア(`../viewer/viewer.html`。ログを見る、コマンドを送る、書き込む) | 要る |
| `pyocd`(Python)と Raspberry Pi Pico(debugprobe) | BLE モジュール HY0020 の最初の書き込み | 無線を使うときだけ(1 回) |
| VS Code の拡張「nRF Connect for VS Code」+ SDK v3.4.2 | BLE のプログラム(`../ble/`)を作り直すとき | BLE のプログラムを変えるときだけ |
| スマホの「nRF Connect」「nRF Connect Device Manager」 | HY0020 が動いているかを見る、BLE のプログラムの書き換え | 無線を使うときだけ |

## 1. リポジトリを手元に持ってくる

1. Git を入れる(<https://git-scm.com/>。入れるときの質問は全部そのままでよい)。GitHub Desktop を使うなら、それだけでもよい
2. リポジトリ `Tokoro0917/KOGUMA-Mk4` を clone する
3. ブランチ **`claude/trusting-dirac-1tdt54`**(タイヤ24mm の機体)に切り替える

**確かめ**: 手元のフォルダに `software/main-controller/KOGUMA-Mk4/CMakeLists.txt` がある。

## 2. VS Code とビルドの道具

1. VS Code を入れる(<https://code.visualstudio.com/>)
2. VS Code の左の「拡張機能」(四角が 4 つの絵)で **STM32Cube for Visual Studio Code**(ST の公式)を入れる
3. 拡張の案内に従って、ビルドの道具を入れる: **Arm GNU Toolchain(arm-none-eabi-gcc)・CMake・Ninja**
   - arm-none-eabi-gcc は **11 以降**(ToraNeko は 13.3.Rel1 で確かめた)。10 以前だと、リンクで `non constant or forward reference address expression for section .ARM.extab` と出て止まる
   - **古い版が入っていたら消す**(先に見つかって使われるため)。版を変えたら `build` フォルダを消してから作り直す
4. VS Code で **`software/main-controller/KOGUMA-Mk4/`** のフォルダを開く → 下の方で CMake のプリセットを聞かれたら **`Release`**(または `Debug`)を選ぶ

**確かめ**(VS Code の「ターミナル」→「新しいターミナル」で、`software/main-controller/KOGUMA-Mk4/` にいる状態で):

```
arm-none-eabi-gcc --version
cmake --version
ninja --version
cmake --preset Release
cmake --build --preset Release
```

- 1〜3 行目: それぞれ版が出る(gcc は 11 以降、CMake は 3.22 以降)
- 最後: エラーなく終わり、`build/Release/` に **`KOGUMA-Mk4.elf`・`KOGUMA-Mk4.hex`・`KOGUMA-Mk4.bin`** ができる
- ブートローダも作れるか: `software/bootloader/` で同じく `cmake --preset Release` → `cmake --build --preset Release` → `build/Release/KOGUMA-Mk4-bootloader.hex` ができる

**だめなとき**

| 出た表示 | すること |
|---|---|
| `arm-none-eabi-gcc ... not found`、`is not a full path and was not found in the PATH` | 道具が入っていないか、PATH に入っていない。拡張の案内で入れ直し、VS Code を開き直す |
| `.ARM.extab` のエラー | gcc が古い(10 以前)。古い版を消して、`build` フォルダを消してから作り直す |
| 道具を入れ直したのに直らない | `build` フォルダを消してから `cmake --preset Release` からやり直す(古い道具の場所が残っているため) |

## 3. STLINK(と、なくてもよい STM32CubeProgrammer)

STLINK で書くのは、**最初に 1 回だけ、ブートローダを書くとき**と、デバッグのときだけです。走るプログラムは、そのあと UART・無線(4 章の `tools/fw.py` かビューア)で書きます。
STLINK のドライバとコマンドの書き込み器(`STM32_Programmer_CLI`)は、2 章の STM32Cube の拡張と一緒に入ります(STM32CubeCLT)。
**画面のある STM32CubeProgrammer は入れなくてよい**(2026-11-29、ユーザー)。つながらないときに Target voltage や読み出しの禁止などを画面で見て直せるので、困ったときに入れる。

1. STLINK-V3MODS を PC の USB に挿す

**確かめ**(機体なしでよい):

- デバイスマネージャーの「ポート (COM と LPT)」に **STMicroelectronics STLink Virtual COM Port (COMx)** が出る。この **COM の番号**を覚えておく(手順の `COM5` はこの番号に読み替える)
- ターミナルで `STM32_Programmer_CLI -l` → ST-LINK の一覧に STLINK の番号(ST-LINK SN)が出る

### 最初のブートローダの書き方(どれか 1 つ)

機体につないで電源を入れてから書く(手順の前後は [BRINGUP.md](BRINGUP.md) の 3 章)。

1. **VS Code で書く**: `software/bootloader/` のフォルダを VS Code で開き、CMake のプリセット `Release` でビルド → **F5(実行)**。STM32Cube の拡張が STLINK で書く
2. **コマンドで書く**(`software/bootloader/` で):

   ```
   STM32_Programmer_CLI -c port=SWD -w build/Release/KOGUMA-Mk4-bootloader.hex -v -rst
   ```

   最後に `File download complete` と `Verify ... OK` のような表示が出れば成功
3. **STM32CubeProgrammer(画面)で書く**: 入れてあるなら、右上で ST-LINK → Connect → Erasing & programming で .hex を選んで Start Programming

**気をつけること**

- STLINK は機体に電気を送らないので、書き込むときも機体の電源を入れる
- つながらない(`could not connect`、`No STM32 target found`)ときは、機体の 3.3V が STLINK に届いているかを見る(STM32CubeProgrammer なら「Target voltage」が約 3.3V か。0.5V 前後なら届いていない)。それでもだめなら BRINGUP.md の 3 章の「だめなとき」(TP4 を 3.3V につないだまま電源を入れる)
- **全部消す(Full chip erase、`-e all`)はしない**(ブートローダも消える)

## 4. Python と書き込み・シリアルの道具

1. Python 3 を入れる(<https://www.python.org/>)。入れるときに **「Add python.exe to PATH」にチェック**を入れる
2. ターミナルで:

```
pip install pyserial bleak
```

**確かめ**(`software/main-controller/` で):

```
python tools/fw.py --help
python tools/mouse.py --help
```

使い方の説明が出ればよい。

- `tools/fw.py`: 走るプログラム(`.bin`)を書く。有線は `--port COM5`、無線は `--ble`(手順は BRINGUP.md の 4 章・9 章)
- `tools/mouse.py`: シリアルを見る・コマンドを送る(`python tools/mouse.py --port COM5 listen --seconds 30`。ログは自動で `logs/` に保存)
- 迷路のシミュレーションの絵(`tools/sim_*.py`)を使うときは `pip install matplotlib numpy` も入れる

## 5. ビューア(Chrome か Edge)

1. `software/viewer/viewer.html` を **Chrome か Edge** にドラッグして開く(Firefox・Safari は有線も無線も使えない)
2. 上の「有線で接続」を押す → STLINK の COM ポートを選ぶ(機体がないときは、選ぶ画面に STLink Virtual COM Port が出るところまで)
3. 「保存先フォルダ」に `software/main-controller/logs/` を選んでおくと、届いたログを自動で保存する

- シリアルは **1Mbaud(1000000bps)**(2026-11-30 に 115200 から上げた。機体・ブートローダ・HY0020・PC の道具をそろえてある)
- 1 つの COM ポートは 1 つのソフトしか開けない。ビューア・`mouse.py`・`fw.py`・VS Code の Serial Monitor のどれか 1 つだけで開く(書き込む前はビューアの接続を切る)

## 6. 無線(BLE)を使うときだけ

### 6.1 HY0020 の最初の書き込み(1 回だけ)

1. `pip install pyocd`
2. Raspberry Pi Pico に debugprobe を入れる(BOOTSEL を押しながら USB に挿す → 出てきたドライブに `debugprobe_on_pico.uf2` をコピー)
3. **確かめ**: `pyocd list` で Pico(CMSIS-DAP)が見える

書き込みの手順は [../../docs/ble.md](../../docs/ble.md) の 6.6。

### 6.2 BLE のプログラムを作り直すとき

VS Code に **nRF Connect for VS Code** を入れ、拡張の画面で **Toolchain と SDK の v3.4.2** を入れる。ビルドの手順は [../ble/README.md](../ble/README.md)。
プログラムを変えないなら要らない(HY0020 に書くファイルは、ビルドしてできたものを使う)。

### 6.3 スマホ

- 「nRF Connect」: HY0020 が `KOGUMA-MK4` として見えるかを確かめる
- 「nRF Connect Device Manager」: 2 回目からの BLE のプログラムの書き換え(`dfu_application.zip`)

## 7. 書き込みの早見

PC の用意ができたあと、ふだん使うのは次のとおり。

| したいこと | すること | くわしく |
|---|---|---|
| 最初にブートローダを書く(1 回だけ) | STLINK で `software/bootloader/build/Release/KOGUMA-Mk4-bootloader.hex`(VS Code の F5、`STM32_Programmer_CLI`、STM32CubeProgrammer のどれか) | この 3 章、BRINGUP.md の 3 章 |
| 走るプログラムを書く(有線) | `python tools/fw.py KOGUMA-Mk4/build/Release/KOGUMA-Mk4.bin --port COM5`(TP1 の線をつなぐ) | BRINGUP.md の 4 章 |
| 走るプログラムを書く(無線) | `python tools/fw.py KOGUMA-Mk4/build/Release/KOGUMA-Mk4.bin --ble`、またはビューアの「書き込み」 | docs/ble.md の 6.3 |
| デバッグ(止めて中を見る) | VS Code(STM32Cube 拡張)で F5。STLINK で書いて `main()` で止まる | CUBEMX_SETUP.md の 11 章 |
| ログを見る・保存する | ビューア(`logs/` に保存)か `tools/mouse.py` | BRINGUP.md の 5 章、docs/log.md |
