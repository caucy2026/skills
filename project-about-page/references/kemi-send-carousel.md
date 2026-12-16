# KEMI 传书「关于」页宣传图下载、更新与验收

## 下载现有图片

打开 [KEMI 开发者平台 → 更多功能 → 资源管理](https://kemi.newlinksz.com/kd/console/more-features/open-resources)，找到 `kemi_s1_xc`（别名「s1的宣传图」），核对获取链接中的 `user_id=8`。点「编辑」，每张图都有「下载」和「复制」。下载后点「取消」即可。左侧「生态资源」管理门户卡片，应用管理负责安装包。

也可免登录打开[公开清单](https://kemi.newlinksz.com/kd-api/api/open/resources?user_id=8&name=kemi_s1_xc)，按 `data.files[].sort_order` 从小到大取每项的 `url` 下载。下载地址随提交变化。校验字节数及 MD5，图片用途限已获准的 KEMI 系列产品。

2026-12-16 核验样本为资源版本 `1.0.2`，5 张 PNG。以下按轮播顺序列出，线上数量和文件名以实时清单为准。

| 顺序 | 文件名 | MD5 |
|---|---|---|
| 1 | kemi-s1-2.png | f73b964e643ddd91fe986cdc5f0ebb4d |
| 2 | KRemote.png | a694cccaa911b7626cef0f632291556e |
| 3 | kemi-s1-3.png | 757a301bd88010d336ddaeb1f0dc902a |
| 4 | kemi-s1-1.png | 0e1757b73c2f88ba091a808b42cec983 |
| 5 | kDesk.png | f60d61dbace988d9ee4051cc1bb9ea82 |

## 更新共享图集

1. 确认授权涵盖共享图集。修改会影响所有读取同一集合的客户端。只查机制、更新技能或下载时不提交。先保存原清单、顺序和原图，供回退使用。
2. 编辑原集合。保留需要的旧图，移除待替换项，添加新文件，拖动列表左侧手柄排序。不要删除整个集合。建议 16:9，重要文字留在画面内侧，传书按覆盖模式裁切。
3. 同时满足后台与传书限制。整套 1–20 张，PNG、JPEG 或 WebP，每张 1 字节至 20 MiB，新增文件合计不超过后台的 200 MB。后台单文件上限为 100 MB，传书仅接收 20 MiB 以内的图片。文件名唯一、无路径分隔符，排序值不重复。
4. **手填全新的资源版本号**。换一张图、增删或只调整顺序都要改。例如当前确为 `1.0.2` 时可用尚未使用的 `1.0.3`。不需要改传书版本或重发安装包。核对完整列表后点「提交」，此时后台才上传文件。
5. 重新读取公开清单，核对 HTTP 200、业务 `status=200`、`data.version`、文件数与顺序。逐一下载 HTTPS 地址并核对 `name`、`size`、`mime`、`md5` 和可解码性。若需回退，用原图原顺序再发一个新版本，避免同版本缓存分歧。

## 客户端何时刷新

以传书 2.0.5+202 的 [关于页](https://github.com/caucy2026/kemi-send/blob/5ff8c6163c72192b0b0d1a34e5009ea4db8632c0/app/lib/pages/about/about_page.dart) 和 [缓存服务](https://github.com/caucy2026/kemi-send/blob/5ff8c6163c72192b0b0d1a34e5009ea4db8632c0/app/lib/service/kemi_marketing_service.dart) 为准。

- 普通构建在关于页初始化时先读本地缓存，约 3 秒后检查一次远端清单。多图每 5 秒轮播，点击图片立即下一张。轮播不会触发网络刷新。开启 `isPublicStoreBuild` 或 `isMacAppStoreBuild` 的构建跳过这套远程加载。
- 优先校验 `active.json` 指向的整套文件，失败再读 `backup.json`。有效缓存版本与清单版本字符串相同就复用。即使同版本 URL、摘要或顺序变化，也不会重下。
- 版本不同或没有有效缓存时，整套下载到临时目录，校验文件头、大小和 MD5 后切换。网络或下载校验失败时继续使用有效缓存，无缓存显示内置介绍。传书缓存目录是应用支持目录下的 `Marketing/kemi_s1_xc`。本机 Mac 实测位于 `~/Library/Application Support/org.kemi.send/Marketing/kemi_s1_xc/`。
- 验收时保留原缓存，重新初始化关于页，必要时彻底退出传书再打开。等待下载完成，核对「产品内容」版本、指示器数量和轮播顺序。再断网重开验证缓存。若仍是旧图，先核对公开版本是否真的变化、构建类型和整套文件校验结果，勿先清除用户数据。
