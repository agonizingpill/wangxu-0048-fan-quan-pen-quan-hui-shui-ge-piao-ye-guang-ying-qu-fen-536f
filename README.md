# 藩泉 · 喷泉回水格漂叶光影区分

北埠花池由一名园务主管与四名巡视员照管。原用 `北埠回水巡簿.csv` 汇总格位告警。阴影和漂叶误报混在一起，告警错格容易扩大打捞，逆光时缺少可验证的无水画面对照。藩泉接收合成偏振和光谱指标、实物格位、无水对照及局部清理回执，向主管提供两条不同关闭路径。

## 启动与角色

```bash
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://localhost:18627/health
```

网关 18627、API 19627、数据库 18127，开放 `/openapi.json` 接口说明。Nginx、Python FastAPI、worker、PostgreSQL、Redis 五服务。域代码在 `backend/domain/`，数据库约束在 `backend/migrations/`。本机安装后端 requirements，配置 `PROJECT_ID`、`DATABASE_URL`、`REDIS_URL` 与 `JWT_SECRET`，执行 `uvicorn main:app` 与 `python -m core.queue_worker`。种子含花池两格和 72 条参考光谱。MIT License。

主管 `admin / admin-wangxu-demo` 开格位和对照库并签闭环，巡检员 `operator / operator-wangxu-demo` 登记观测、无水照片和打捞，观察者 `viewer / viewer-wangxu-demo` 核对结果。先登录 `/auth/login` 取得 JWT Bearer。

## 日常剧本

1. 07:50 查 `FOUNT-NORTH` 的 `CELL-1` 和 `CELL-2`，核对实物标记及每格回收质量上限。
2. 08:00 在一号格登记偏振竖、横分量 0.23、0.12 与 0.92 眩光，送 worker 评估。
3. 08:10 查看模型为阴影候选；强光时必须留同一格无水照片。错误标志或格上仍有水被拒。
4. 08:25 巡检员录入 `NO-FLOW-NW1` 见证与无叶画面，主管签阴影误报。
5. 08:40 二号格录高近红外和纹理样本，预测为漂叶。
6. 08:50 局部打捞申报若超 160 g 或借另一格填写被拒。
7. 09:00 提交 120 g 与清理后回执，主管签叶子清理完成，留两种处理证据供核看。
8. 09:10 主管对某一班开一班抽簿，按各格入选概率抽最多四格停水拍照，估全池阴影格里混着漂叶的份额。

特征为偏振差比、近红外与红光差比、纹理及双偏振总亮度。标准化后使用 RBF SVM，每类至少 12 个审核样本，固定概率拟合随机状态。置信低于 0.79 或眩光不低于 0.80 强制无水证据，物理核确认可覆盖模型候选，清理记录后不能回写干预前无水画面。光谱标签和结论在 `signatures.py`、`closures.py` 与迁移约束定义。

## 停水抽簿

每班（`period_code`，如 `AM`）对每个回水电路各开一份抽簿：`POST /circuits/{code}/dry-surveys`。抽簿在本班内只建一次，两人同时提交会拿到同一份名单与各格当时的入选概率；名单落库后不再变动，避免一张照片左右全班估数。

- 每格一票：每个实物格只取它最难判的那张阴影警报入选（光模似然最小者），同格多张警报不重复加权。
- 每班抽至多四格，不足四格则全拍。难判格按入选概率取舍，判分把握高的格保留较小概率，始终有入选机会。
- 各格入选概率由 `difficulty+0.05` 归一化后做系统 PPS 抽样给出，`inclusion_prob` 即该格被抽中的概率，同时落库。
- 拍照 `POST /dry-surveys/{survey_code}/photos`：须给原格 `physical_marker`，停水格面可见（`water_absent`），记录有叶/无叶。打捞前必须拍照；已签闭环的迟到照片归原班补录（`late=true`）。
- 估数 `GET /dry-surveys/{survey_code}/estimate`：按 `1/inclusion_prob` 加权，一格照片只代表该格。缺照时按“缺格有叶”“缺格无叶”分别给出两个估数；迟到照片补齐后合成单一结果，`status` 由 `provisional` 变 `settled`。

