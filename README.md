# JMH Daily Hub · 个人每日晨报总控台

> 每天早上喝咖啡时刷 5 分钟，把工作技术、高尔夫、吉隆坡天气、电竞赛事与悬疑影视一网打尽的个人专属仪表盘。

## 架构特点
- **晨间咖啡杂志风 + 深烘暗黑模式**：暖米白纸感排版，支持一键切换昼/夜主题（自动记忆偏好）。
- **纯静态零构建、零外部 CDN/字体依赖**：纯 HTML / CSS / Vanilla JS，加载速度极快，**中国与马来西亚双端免 VPN 直连**，完美适配 GitHub Pages 与 EdgeOne Pages 免费托管。
- **零第三方 pip 依赖的 Python 抓取器**：`scripts/fetch_daily.py` 仅使用 Python 3 标准库，自动拉取免 Key 免费公开源并生成 `data/daily.json`。

---

## 核心四大板块

### 1. 工作区 · AI DC & Cisco 每日 5 条头条
- 自动聚合 Cisco Data Center / Cisco Blog / NVIDIA Blog / Data Center Dynamics / ServeTheHome / Ars Technica RSS，按类别均衡精选 5 条核心动态。
- 每条附带 **「一句话技术要点」**、分类筛选与 **「标为已读」** 晨读进度条（按日保存在浏览器本地）。
- 支持可选接入本地 **Ollama** 自动生成中文一句话提炼（无 Ollama 时自动优雅降级）。

### 2. 高尔夫 & 吉隆坡天气区
- **Bukit Jalil / 吉隆坡天气 & 午后雷暴预警**（Open-Meteo 免费实时接口，前端支持一键刷新）：
  - 自动给出 **「今晚 18:00–21:30 打 150 颗球适宜度」**（绿灯冲 / 黄灯挑遮雨打位 / 红灯避雷）与 **「本周六早场 07:00–11:00 开球指数」**。
  - 内置今日分时降雨概率柱状图，高亮夜间练球窗口。
- **巡回赛领先榜 & 球具热点**：一键切换 **PGA Tour / LPGA / DP World Tour（欧巡赛）** 榜单（ESPN 免 Key 公开接口），下方聚合 MyGolfSpy / GolfWRX 球具热点。

### 3. 电竞区 · CS2 & 英雄联盟（带全局防剧透开关）
- 追踪 **CS2（Major / IEM / BLAST）** 与 **英雄联盟（LPL / LCK / MSI / 全球总决赛）** 昨夜赛果与近期焦点赛程，以及 HLTV / Dot Esports 快讯条。
- **防剧透模式（默认开启）**：全局隐藏昨夜比分与小局详情，仅显示对阵与无剧透补录像建议；点击任意单场卡片可单独解锁或再次隐藏。

### 4. 影视雷达 · 悬疑 / 韩剧 / 院线大片
- **院线/流媒体大片上映倒计时 & 三站评分监控**：自动按日计算距离《沙丘 3》《复仇者联盟：毁灭日》《沈腾 2027 春节档》《奥德赛》等重点影片的上映天数，并展示豆瓣 / IMDb / 烂番茄评分。
- **每周 Netflix / Disney+ 精选**：支持按 `悬疑推理`、`热门韩剧`、`Netflix`、`Disney+` 快速筛选。

---

## 本地运行与日常使用

### 1. 拉取最新晨报数据
```bash
python3 scripts/fetch_daily.py
```
如果本机运行了 Ollama 并希望用本地大模型提炼工作区中文一句话要点：
```bash
python3 scripts/fetch_daily.py --ollama qwen2.5:7b
```

### 2. 本地预览站点
```bash
python3 -m http.server 8080
```
浏览器打开 `http://localhost:8080` 即可预览。

### 3. 自定义片单与电竞赛程
- **修改院线倒计时 / Netflix & Disney+ 片单**：直接编辑 `data/watchlist.json`。
- **自定义置顶电竞场次（可选）**：新建 `data/esports_matches.json`（JSON 数组），脚本会自动优先读取。

---

## 免费部署与每日自动更新

### 方式 A：GitHub Pages（最简）
1. 将本目录推送到你的 GitHub 仓库 `jmh-daily-hub`。
2. 在仓库 **Settings → Pages** 中将 Source 设为 **Deploy from a branch** → 选择 `main` 分支根目录 `/ (root)`。
3. 内置的 `.github/workflows/daily-update.yml` 会在每天 **06:30 GMT+8** 自动运行 `scripts/fetch_daily.py` 并提交更新后的 `data/daily.json`（也可在 Actions 页面随时手动点击 **Run workflow** 触发）。

### 方式 B：腾讯云 EdgeOne Pages（中国大陆直连更快）
1. 在 EdgeOne Pages 控制台关联同一个 GitHub 仓库 `jmh-daily-hub`。
2. 构建命令留空（纯静态无需构建），输出目录填 `.`。
3. 每次 GitHub Actions 每日更新 `data/daily.json` 后，EdgeOne Pages 自动秒级同步发布。
