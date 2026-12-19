# Changelog

## [0.11.0](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.10.0...jazzy-v0.11.0) (2026-12-19)


### Neue Features

* **estop:** audit e-stop and reset, explain refused reset ([c733145](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/c73314521281e765797b70fd9299bb8592b7c0b6))
* **estop:** audit e-stop and reset, explain refused reset ([3c9e535](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/3c9e535f96814b8305144ddba841671750796695))
* promote e-stop audit, per-robot login, config validation to jazzy ([eee3f64](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/eee3f64bf13f5d4eb7279ae00537a36d33b41c77))


### Bug Fixes

* **config:** no LAN addresses in the repo; validate fleet broker and DDS peers ([8da358b](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/8da358bdfa64137bd221a387f602a945f19e4c38))
* **config:** no LAN addresses in the repo; validate fleet broker and DDS peers ([fc6193d](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/fc6193db6e4e5c5c72c616a60e6e97cd07f6e9d3))
* **maps:** accept the quoted NAV_MAP value in .compose.env ([a2498a1](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/a2498a19e7a01beed68b9d8ae37e7ab29ff45862))
* **maps:** accept the quoted NAV_MAP value in .compose.env ([8476877](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/8476877c8137fb3d57cc0a57ea69284df3d3f6dc))
* **security:** no built-in web password, allow-list on the config page ([9950d57](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/9950d57767409b4589df367de1e960e16ddf4af0))
* **security:** no built-in web password, allow-list on the config page ([a9baa82](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/a9baa8256a9b29ad1f2f5daa7c98c2692d9a0db0))


### Dokumentation

* **weblogin:** the image runs python3, not python ([eeab084](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/eeab08436b8e0e79206abc244415cd6596078169))

## [0.10.0](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.9.0...jazzy-v0.10.0) (2026-12-18)


### Neue Features

* **navigation:** add Save & navigate ([8df9ce2](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/8df9ce2f6d8f3ae3cd0ca19cde90d6c11feb1cd3))
* **navigation:** add Save & navigate ([c8959cc](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/c8959cc1eb3eb041d7779dbe55d0918a8f257b3c))
* promote Save & navigate to jazzy ([715a7e5](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/715a7e581b74c4356378d75c0a8263b756d5ac7b))


### Dokumentation

* state the license in the README ([4253033](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/42530331b096fe4211df046755bbe436d57a84d2))
* state the license in the README ([203e113](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/203e1136142fa4c0ee7ef7535b68f89f7e6bbcef))

## [0.9.0](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.8.1...jazzy-v0.9.0) (2026-12-11)


### Neue Features

* **navigation:** promote save and load maps to jazzy ([719cb0b](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/719cb0b1e72a43a4ecb7d350473ebea1899e8dc6))
* **navigation:** save and load maps ([b08f932](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/b08f9322ae0fd7a6b6d2a8015823cd6a011bd480))
* **navigation:** save and load maps ([6757e46](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/6757e46d98d8913b56fa136b46aa3dfaedb29761))

## [0.8.1](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.8.0...jazzy-v0.8.1) (2026-12-08)


### Bug Fixes

* derive ROS container names from the robot type ([64e4eb6](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/64e4eb6d1975417c0c524bc879cc21202f3bf801))
* derive ROS container names from the robot type ([00a68de](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/00a68de2ec54ae5fc40cf92096d2d3c5f6e9d06c))

## [0.8.0](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.7.0...jazzy-v0.8.0) (2026-12-08)


### Neue Features

* **webapp:** production server, persistent data, configured joystick limits ([e60f707](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/e60f707b89f6b5287c57c36f35416213612af8f6))
* **webapp:** production server, persistent data, configured joystick limits ([6175e75](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/6175e7568834b42062272220459e12d50663b500))


### Bug Fixes

* **navigation:** send goal as map PoseStamped with a real quaternion ([837c294](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/837c29433f5f660ff40174c4cd1075c2b41cfbd1))
* **navigation:** send goal as map PoseStamped with a real quaternion ([e31780b](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/e31780b1c4b51373799acec732ddc8c6309f3d06))
* **safety:** login + CSRF for all controls, real e-stop, stream reconnect ([67d8247](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/67d8247a926f9c9d397e07277e7d8ffe0b34621b))
* **safety:** login + CSRF for all controls, real e-stop, stream reconnect ([06ee150](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/06ee15078281f042c6a528380eea5c30615e336d))

## [0.7.0](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.6.0...jazzy-v0.7.0) (2026-07-21)


### Neue Features

* **config:** make Robot type a dropdown (cmexamini/cmexaiii) ([8b4790f](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/8b4790f920e386c5fc0ee7d317fee5c31ab9dce1))
* **config:** login for the config page + Robot type dropdown ([41d6a5a](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/41d6a5a6febe0ad938c583dc6a04b43a72c0f45d))
* **config:** seed the config-page login user on container boot (replaced in 0.11.0 by a per-robot password set by deploy.sh) ([6e98c4b](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/6e98c4b8751d8ae758f5bf2403d5f55aebc453da))
* promote config-page fixes + centered badge to jazzy ([31793e0](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/31793e0d8f70f9955015a0d360c4fa22ac0a5b11))
* promote config-page fixes to jazzy ([f791b5c](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/f791b5c9a0354e177301a10fcb00ffb1dede66cd))


### Bug Fixes

* **config:** stop multi-line {# #} comment leaking on config page ([0cf5e49](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/0cf5e49c49c1a889e11a264ae964a814aa9746a5))
* **config:** stop multi-line comment leaking on config page ([7c89522](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/7c8952218df7a1814e2ac8c8f6cb20b42d725f83))
* promote config-comment fix to jazzy ([7bc3c2b](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/7bc3c2b95180519683a349c4b7ebdddde8414112))
* **ui:** center robot state badge in the navbar ([562e794](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/562e7940d0d6e06836f4cfa973b53ef02effc1ad))
* **ui:** center robot state badge in the navbar ([1427f41](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/1427f41e287b078323963c6ab488936af10d701a))

## [0.6.0](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.5.3...jazzy-v0.6.0) (2026-07-21)


### Neue Features

* **cmexamini:** per-instance config + config-driven robot shape ([b66a185](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/b66a185ee709976e59569dc10858010cedddfa82))
* **cmexamini:** per-instance config + config-driven robot shape ([7ea1485](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/7ea1485345c2748046c7dd8cc58740a92c83d04c))
* **config:** one-click Apply + live runtime reload (Phase 3, webapp) ([d7bba69](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/d7bba69bd3a3c121617d4fa28ff51e8dde6bf110))
* **config:** one-click Apply + live runtime reload (web-config Phase 3, webapp) ([923c4aa](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/923c4aacd841c9086e7b734f4f6ffdd2e5aa056c))
* **config:** robot configuration page (web-config Phase 2) ([73105f6](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/73105f697511147ae8a94db1a4772f05b7516006))
* **config:** robot configuration page (web-config Phase 2) ([1f6a123](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/1f6a1238a6fa05ded87d8da1065696115b069639))
* **config:** webapp reads robot.yaml (web-config Phase 1) ([059a0d7](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/059a0d7b5d3fc54f27402f48afd387de330d8456))
* **config:** webapp reads robot.yaml (web-config Phase 1) ([246a8b4](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/246a8b4a61220ef0408543b9bf0d1ecd02cca37b))
* promote web robot-config to jazzy ([2ab410c](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/2ab410cbebd2873718e7c67631b94e6f197e115a))

## [0.5.3](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.5.2...jazzy-v0.5.3) (2026-07-18)


### Bug Fixes

* **navigation:** move extra_js block outside the inline script ([caad799](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/caad799f0665ee1cc2aa6b7e816dd3af5bbf14c9))
* **navigation:** stop nested &lt;script&gt; from killing the page JS ([bf9ee2f](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/bf9ee2f7672a626dbe5a38fc83799902127d8339))

## [0.5.2](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.5.1...jazzy-v0.5.2) (2026-07-18)


### Bug Fixes

* **navigation:** keep Position tile live under continuous odometry ([eb4c150](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/eb4c15044ac43e7d74b0cb6cde64944d382f938d))
* **navigation:** keep Position tile live under continuous odometry ([a71c660](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/a71c660d4c795eb31a57bf42495819e70872e13b))

## [0.5.1](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.5.0...jazzy-v0.5.1) (2026-07-18)


### Bug Fixes

* **deps:** add tzdata so pose-save renders don't 500 ([cee5b67](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/cee5b67f9a395db5bd8a9eca4044ebdfb6490af9))
* **deps:** add tzdata so pose-save renders don't 500 ([1a75d96](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/1a75d963ee4c2d6fd292e08f19e21bdddb8cae41))

## [0.5.0](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.4.0...jazzy-v0.5.0) (2026-07-17)


### Neue Features

* **navigation:** drive Position tile from map-frame robot_pose ([29c6b48](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/29c6b48931ff03caafc78ac451877104b97e9c3c))
* **navigation:** drive Position tile from map-frame robot_pose ([ed34d9e](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/ed34d9eda79e70ce24cd39593bc5425537d64871))
* **navigation:** live SLAM map via rosbridge WebSocket ([063a777](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/063a77737456f1804bb5430271baca5f9c7d9ba7))
* **navigation:** live SLAM map via rosbridge WebSocket ([933752d](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/933752dbae16c46d753f62648d2477f4d3326050))
* **navigation:** save current pose with auto-name, map_id and timestamp ([42e00d0](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/42e00d04dd35e2d3dc00bbe0049b45c9ecf7e736))
* **navigation:** save current pose with auto-name, map_id and timestamp ([b5a31b8](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/b5a31b8684c468d0e3aaf3055285b4d1da5e8a66))
* **navigation:** show live nav feedback (distance/ETA/recoveries) ([3441a9c](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/3441a9c4a57dfde42f0b4d995b4befe93f911b19))
* **navigation:** show live nav feedback (distance/ETA/recoveries) ([e244774](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/e244774a35a45430ca6f3c8a77ac4b7f0c22dffd))
* **teleop:** add live odometry mini-tile ([8759fd0](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/8759fd0e953bd269e094472a892c1eb1a2acb4fa))
* **teleop:** add live odometry mini-tile ([6e2a56e](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/6e2a56eec9181d300bdd086db0296ac26ffca55b))


### Bug Fixes

* **navigation:** stay on navigation page after saving/navigating a pose ([20aa3d5](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/20aa3d57fdd5484d936d5c51c0c129cfd8cfe163))
* **navigation:** stay on navigation page after saving/navigating a pose ([1204e36](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/1204e367ace08b50aa55c8874e2aa515be60eb9c))
* **sse:** coalesce odometry backlog so velocity/pose panels stay live ([737901e](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/737901ea73d9e8bec2a7d144c3c3c5cb8d1bd436))
* **sse:** coalesce odometry backlog so velocity/pose stay live ([749a6fd](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/749a6fd3b2ae19b74deaa46303e2b8b8f76e7c6b))
* **sse:** give each connection its own queue so tabs stop stealing messages ([228e52f](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/228e52f510e72cda14f4530b8d272ed2dc30bc92))
* **sse:** per-connection queues so browser tabs stop stealing each other's messages ([bfd7e31](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/bfd7e31218dd354400961a0b8ab4a2b508e16e74))
* **teleop:** convert motor input_voltage from mV to V in voltage tile ([5a65b28](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/5a65b286e1e9413c8f0ef7efcac846b784b0746d))
* **teleop:** lower server-side linear_x clamp to 0.31 m/s ([59a0d25](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/59a0d25229ada8a06c935b7bc795a08d6697c8ab))
* **teleop:** lower server-side linear_x clamp to 0.31 m/s ([aa7e2b9](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/aa7e2b923b0a4b1a6f8307b8049b2c024dcd191d))
* **teleop:** show motor voltage in volts (mV-&gt;V) in voltage tile ([9434c94](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/9434c9432dd40db9afd0ab4672ff8d55ee2b8dd2))
* **webapp:** throttle odometry velocity so the display stays real-time ([a0d06d4](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/a0d06d433021feb81c36c09dd58ac306fa74dd5c))
* **webapp:** throttle odometry velocity so the display stays real-time ([72177de](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/72177de2cdd4a2ec628217a5305c61a9c7bd676c))

## [0.4.0](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.3.1...jazzy-v0.4.0) (2026-06-23)


### Neue Features

* **versions:** show deployed service versions in navbar ([6f900a6](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/6f900a61af573e33233d4a9b4f2626936f8292a0))
* **versions:** show deployed service versions in navbar ([0b1a9fe](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/0b1a9fe75d4c03401615ca38bc2032db6dfcb259))

## [0.3.1](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.3.0...jazzy-v0.3.1) (2026-06-19)


### Bug Fixes

* **ui:** read motor velocity under the actual dict key ([f8f303c](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/f8f303c2c80fb5dd042ebe033c5962559793fc9f))
* **ui:** read motor velocity under the actual dict key ([398d670](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/398d6709c593b8099f0ce8bd1272d099a87869ee))
* **ui:** show actual system-pi values instead of bucket summaries ([015a21e](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/015a21efcdcd905bcd05f64d958946cdf06ab932))

## [0.3.0](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.2.0...jazzy-v0.3.0) (2026-06-12)


### Neue Features

* **webapp:** touch-joystick teleop + 4-page mobile-first dashboard ([#21](https://github.com/cme-research/cmeresearch_amr_webcontrol/issues/21)) ([#22](https://github.com/cme-research/cmeresearch_amr_webcontrol/issues/22)) ([8a47778](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/8a4777831094e862699f3cab2d5ab684771859a4))

## [0.2.0](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.1.3...jazzy-v0.2.0) (2026-06-05)


### Neue Features

* **ui:** professional-restraint style overhaul ([#18](https://github.com/cme-research/cmeresearch_amr_webcontrol/issues/18)) ([6650803](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/6650803668151167ef17c35e0c66aebb6dfc6abe))
* **ui:** show System Status as text + fix topic-config passthrough ([#17](https://github.com/cme-research/cmeresearch_amr_webcontrol/issues/17)) ([64c1fbc](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/64c1fbc198ddfea9adebacec91eced8f02a6728e))

## [0.1.3](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.1.2...jazzy-v0.1.3) (2026-05-31)


### Bug Fixes

* **entrypoint:** drop redundant in-container mosquitto broker ([#13](https://github.com/cme-research/cmeresearch_amr_webcontrol/issues/13)) ([2a3e284](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/2a3e284f60ce667405eb451a8f9ea8b1000624e2))
* **webapp:** subscribe to base/odometry; display host/disk/throttle ([#14](https://github.com/cme-research/cmeresearch_amr_webcontrol/issues/14)) ([f95c149](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/f95c149845b2f60ac079e761202594616734b8a8))

## [0.1.2](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.1.1...jazzy-v0.1.2) (2026-05-29)


### Bug Fixes

* **config:** correct cmexa-001 -&gt; cmexaiii-001 namespace in three topic paths ([e62b781](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/e62b7815269973beaf2c2c791681717a3d58f32a))
* **config:** correct cmexa-001 → cmexaiii-001 namespace in app_config.json ([1b34113](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/1b341135db06a8a6e3ec9d568e1c6aec704690f7))

## [0.1.1](https://github.com/cme-research/cmeresearch_amr_webcontrol/compare/jazzy-v0.1.0...jazzy-v0.1.1) (2026-05-24)


### Dokumentation

* add release and CI badges ([b28437e](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/b28437e0219312a93e39204bb8361c87df879380))
* add release and CI badges to README ([805036c](https://github.com/cme-research/cmeresearch_amr_webcontrol/commit/805036c40e43f49cf0b8b466660e6d92f6767a12))
