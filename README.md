# GRIDVIEW（PoC）— 鈴鹿サーキットの席を、座って選ぶ

F1観戦チケット予約サイトの試作です。鈴鹿サーキットの地形・コース・スタンドを地図データから実寸で再現し、
選んだ席に座った視点でコースを見渡せます。**日程・料金・空席はすべて架空で、実際の予約はできません。**

## 動かし方

ブラウザのセキュリティ上、`index.html` をダブルクリックするだけでは動きません。ローカルサーバーを立ててください。

```bash
cd web
python -m http.server 8000
```

ブラウザで http://localhost:8000 を開きます。Three.js は `web/vendor/` に同梱しているので、ネット接続は不要です（Google Fonts だけ読み込みます。オフラインなら代わりのフォントになります）。

## 画面の流れ

1. トップ：真上から見たサーキット全体（ゆっくり回転）
2. 「チケットを購入」→ カメラが傾いて立体になり、地図から**場所（スタンド・エリア）**を選ぶ
3. スタンドに近づき、**列**を選ぶ（3Dのスタンドにマウスを重ねると列が光る）
4. 列の中の**席**を選ぶ（3Dの席か、右パネルの番号）
5. その席に座った視点へ移動。ドラッグで見回し、ホイールでズーム。スタンド・エリア・列・番号を表示
6. カートに入れる → 予約内容の確認 → 予約完了（デモ）

## 地図データを作り直す

```bash
cd pipeline
pip install numpy pillow requests
python fetch.py   # 初回だけ。OSM・国土地理院からダウンロードして cache/ に保存
python build.py   # web/assets/ に scene.json・stands.json・terrain.bin を出力
```

## フォルダ構成

```
pipeline/            Python：地図データ → ブラウザ用データ
  config.py          範囲・席の寸法などの設定
  fetch.py           ① 取得（OSM・国土地理院 標高タイル・コース中心線）
  project.py         ② 緯度経度 → メートル座標
  features.py        ③ コース・ピット・スタンド・コーナー名を抽出
  terrain.py         ④ 地形の高さ格子＋コース周りの整地
  seats.py           ⑤ スタンド → エリア・列・席の枠組み（目の位置の式）
  build.py           ⑥ まとめて出力
web/
  index.html, css/style.css
  js/main.js         起動・手順の切り替え・クリック処理
  js/data.js         assets の読み込み
  js/scene/          world（光・影・AO）/ terrain / track / stands / seats / cars
  js/camera/rig.js   カメラの移動（地図・スタンド・席視点）
  js/booking/        store（予約状態）/ seatGeometry（席⇔座標）/ availability（架空の空席）
  js/ui/             panel / labels / modal
  assets/            build.py の出力
  vendor/            Three.js r170（MIT）
```

## データの出典

- 地形・スタンド・コース幅・コーナー名：© OpenStreetMap contributors（ODbL）
- 標高：国土地理院 標高タイル（5mメッシュ／10mメッシュ）
- コース中心線：bacinger/f1-circuits（MIT）

## PoC で割り切っていること（次の段階で直す）

- 建物（ピットビル・観覧車など）と木はまだ置いていない
- コース中心線は簡略化されたデータなので、デグナー付近などの形が実物より角ばっている（OSMのコース区間から作り直す予定）
- スタンドの形は「長方形の段」で近似。屋根・通路・階段は無い
- 席の数・料金・空席は架空
