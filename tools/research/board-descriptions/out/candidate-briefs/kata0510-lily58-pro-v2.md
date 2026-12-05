# Pro_V2

Board `kata0510-lily58-pro-v2` from https://github.com/kata0510/Lily58 at `58c649797c18`, file `Pro_V2/Pro_V2.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/kata0510/Lily58/58c649797c185b7b32b9928d4546665153cfacfd/doc/buildguide_jp.md, https://raw.githubusercontent.com/kata0510/Lily58/58c649797c185b7b32b9928d4546665153cfacfd/doc/parts-shoplist_JP.md, https://raw.githubusercontent.com/kata0510/Lily58/58c649797c185b7b32b9928d4546665153cfacfd/Pro_V2/README.md.

## Description (upstream)

Other documents in the repository:

[doc/buildguide_jp.md]
必要部品:
パーツ名 | 個数 | 備考
Lily58 PCB | 2枚 | 
Lily58 ケース | 1セット | 
ProMicro | 2個 | はんだ付けの回数が減り、破損しやすいコネクタのため交換が可能になるため別売のコンスルーの使用を推奨
キースイッチ(CherryMX,PG1350) | 58pcs ※ | ALPS軸非対応
キーキャップ | 1U 56個 1.5U 2個※ | 1.5Uの部分は1Uでも可
ダイオード 1N4148 | 58本(個) | 
タクトスイッチ | 2個 | 
TRRSジャック | 2個 | 
M2 スペーサー 6mm,10mm | 10個,4個 | 
M2 ネジ 5mm | 28個 | 
TRS(TRRS)ケーブル | 1本 | AUXケーブルと言われるオーディオ用のケーブルです
MicroUSBケーブル | 1本 | Pro Micro側のコネクタの耐久性が低いためマグネット式を推奨

※キットには付属していないため用意が必要です。

ダイオードを取り付ける:
**ロープロファイルスイッチを使用する場合スイッチを取り付けるアクリルプレートとPCBの間の高さを稼げないため別売の表面実装ダイオード(1N4148W)を使用することを推奨します。
付属の足付きダイオードを使用する場合ははんだ付けした面の飛び出しを最小限にする必要があります。(足をカットしてからはんだ付けを行う)**

このPCBはリバーシブルなので片面づつに部品を実装していきます。ダイオードを実装する面(オレンジの部品が見える方)が裏面の扱いになります。

横から見るとこのような図になります

ダイオードの足を曲げます。
ケース3枚を重ねた状態のものに押し当てると簡単にダイオードの足を曲げることができます。 

 PCBの裏側(スイッチやProMicroを取り付けるのと反対側)に折り曲げたダイオードを差し込みます。 
ダイオードには向きがあります。PCBの表記を確認して正しい方向に差し込んで下さい。 
以下の画像のようにダイオードの黒い線が常に基板の表示の三角形の横棒のある方向に向いた状態ではんだ付けをしてください。向きが正しくないとキーが反応しません。

裏側からはんだ付けを行いますが落ちてしまうため、マスキングテープなどで止めます。止める際にダイオードが浮かないようにテープの上から力を加えて抑えながら仮固定します。

はんだ付けを行います。

はんだ付けが終わったらダイオードの足をニッパー等でカットします。カットするときに足が飛びやすいため、手で足をつまみながらカットしましょう。
カットが終わったら10mm(長いスペーサー)を取り付けします。

TRRSジャック/リセットスイッチをはんだ付けする:
表面の左上にTRRSジャックを取り付けします。どちらも裏返してはんだ付けする際に落ちたりずれやすいのでマスキングテープなどで仮固定します。
 
裏側からはんだ付けをします。

OLED用を使用する場合(オプション):
OLEDを使用する場合は表面のProMicro近くの4つのパッドをジャンパさせてください。

コンスルーを使用する場合:
コンスルーを使用する場合は以下のような取り付け方法を行ってください。
HelixのビルドガイドのProMicroの章を参考にはんだ付けを行います。
ProMicro側のみはんだ付けを行い、PCB側ははんだ付けしません。
はんだ付けが終わった後は浮きが無いようにしっかりと差し込みます。

付属のピンを使用する場合:
Pro Microを袋から取り出し、足が長い方を下にして以下の画像の赤線の内側のPCBの線で囲まれている列を確認してPCBに差し込みます。左右で差し込む場所が異なるため注意してください。 

Pro Microをその上から部品が乗っている面を下向きにして取り付けします。
ProMicro側をはんだ付けをします。

ProMicro側をはんだ付け後マスキングテープ等で固定し基板の裏側からはんだ付けを行います。 
はんだ付け後ニッパーなどで余っているピンをカットします

[doc/parts-shoplist_JP.md]
パーツ名 | 販売店舗 | 備考
Lily56 ケース | 遊舎工房レーザーカットサービス | Lily58/case/yushakobo-A4.aiデータをA4サイズで発注
|ProMicro|遊舎工房
 TALP KEYBOARD||
|キースイッチ|遊舎工房
TALP KEYBOARD||
|キーキャップ|遊舎工房
TALP KEYBOARD|CherryMX系はTALP KEYBOARD、Kailhロープロ系は遊舎工房での取り扱い|
|ダイオード 1N4148|秋月電子
TALP KEYBOARD||
タクトスイッチ | 秋月電子 | すべて白色のスイッチは国内取扱いなし
TRRSジャック | 秋月電子 | 
|M2 スペーサー 6mm,10mm|ヒロスギネット(6mm)
ヒロスギネット(10mm)||

[Pro_V2/README.md]
description:
- MCU: RP2040
- PCBA Design
- Backlight Support
- Firmware: QMK Firmware

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 290.06 × 130.0 mm; 312 footprints, 240 nets.
- Corpus tags: 2layer, keyboard, usb2.
- Parts: ICs: 2× AMS1117-3.3, 2× W25Q128JVPIQ, 2× USBLC6-2SC6, 2× RP2040; timing: 2× 12MHz; connectors: 2× AudioJack4 [PJ-320], 2× USB_C_Receptacle [USB_C_Receptacle_HRO_TYPE-C-31-M-12], 2× OLED [OLED_4Pin]; switches: 58× SW_Push [MX_Socket]; also 18 resistors, 34 capacitors, 116 diodes.
- Text on the board: Lily58 Pro v2 PCB 24-07-28 / 240623 - Lily58 Pro v2 ver12.
