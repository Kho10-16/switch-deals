# 技术方案：推荐分加入网上评分

需求见 [requirement.md](requirement.md)，括号里的 R / D 编号与其对应。

## 1. 流程

```
fetch.py → deals.json → ratings.py → ratings.json → build.py → site/data.json → 网页
```

| 文件 | 改动 |
|---|---|
| `ratings.py` | 新增：匹配游戏、抓评分、维护缓存 |
| `ratings.json` | 新增：评分缓存，提交到仓库 |
| `ratings_override.json` | 新增：人工指定或屏蔽匹配，提交到仓库 |
| `build.py` | 新推荐分、精选规则、`data.json` 新字段 |
| `site/index.html` | 评分展示、筛选、排序、说明文字 |
| `.github/workflows/daily.yml` | 新增评分步骤，提交缓存 |
| `README.md` | 更新流程说明 |

只用 Python 标准库，不新增密钥。

## 2. 评分来源

### Steam

| 用途 | 地址 |
|---|---|
| 搜索 | `store.steampowered.com/api/storesearch/?term=…&l=…&cc=…`（港区 `tchinese`/`HK`，日区 `japanese`/`JP`） |
| 英文名、好评率、发行商 | `store.steampowered.com/app/<id>/?l=english` 页面（一次请求取全） |

- 旧接口 `/appreviews/<id>?json=1` 实测 302 跳到首页，不能用。
- 好评率取自页面中 `data-featuretarget="appreviews"` 元素的 `data-props` JSON：优先 `summary_options.summaryGlobalNoOutliers`，没有则用 `summaryDisplayed`。分数 = `nReviewsPositive / nReviews × 100`。（D1）
- 页面上直接显示的好评率可能只统计当前语言，不要用。
- 请求带年龄确认 cookie：`birthtime=0; lastagecheckage=1-0-1990; wants_mature_content=1`。
- 排除 DLC、原声、Demo：看页面上的 `game_area_dlc_bubble` / `game_area_soundtrack_bubble` 标记和标题关键词。页面 JSON 里的 `app_type` 对 DLC 也是 0，不能用。

### Metacritic

- 地址：`www.metacritic.com/game/<slug>/`。`robots.txt` 对通用爬虫禁止 `/search`，所以只用 slug 直达，不用站内搜索。
- 解析 JSON-LD 的 `aggregateRating`，取 `ratingValue` 和 `reviewCount`。
- 页面存在但没有 `aggregateRating`，视为没有媒体分。

## 3. 匹配

每款游戏依次执行：

1. 查 `ratings_override.json`，有记录就直接采用。
2. 清理标题：去掉 ™®©、`Nintendo Switch (2) Edition`、豪华版/完全版等后缀；拆出括号里的英文名。
3. 用清理后的标题搜 Steam，归一化（小写、去标点空格）后必须相同，或相似度 ≥ 0.9 且长度 ≥ 10、互不为前缀，才采用。标题中的数字（含罗马数字、全角数字）必须一致，防止配到续作。
4. 用英文名生成 Metacritic slug。英文名依次取自标题本身、括号、Steam 页面。
5. 核对 Metacritic 页面标题与英文名，规则同第 3 步，并要求平台列表里有 Switch 或发行商对得上。网址写法依次尝试去掉 `&`、`&` 换成 `and`、保留 ` -X-` 的连字符。
6. 从中外混排标题里截出的片段（如“正義英雄 Capes”里的 Capes）不可靠，发行商也对得上才采用。

DLC、季票、升级包、服装包不匹配，按暂无评分处理。同一款游戏的港日区条目各自匹配，相同 appid 或 slug 在一次运行内只请求一次。

`ratings_override.json`：

```json
{
  "HK:70010000000000": {"steam": 504230, "mc": "celeste"},
  "JP:70010000000001": {"skip": true}
}
```

## 4. 缓存与抓取

`ratings.json` 以 `区域:id` 为键：

```json
{
  "HK:70010000000000": {
    "steam": {"id": 504230, "name": "Celeste", "score": 97.4, "n": 136057, "level": 9, "checked": "2026-12-23"},
    "mc": {"slug": "celeste", "score": 92, "n": 37, "checked": "2026-12-23"}
  }
}
```

两个来源各记查询日期，没匹配到的只有 `checked`。缓存保存原始结果，评测数门槛在 `build.py` 里判断，改门槛不用重抓。

| 情况 | 重查间隔 |
|---|---|
| 有可用评分 | 30 天 |
| 没有可用评分 | 60 天 |
| 请求失败（超时、403、429、5xx） | 下次运行，保留旧值 |

- **顺序：** 未查过的先查，其中按现有推荐分从高到低；然后是最早到期的。
- **限速：** 每个网站单线程，两次请求间隔 ≥ 1 秒。
- **时间上限：** 环境变量 `SD_RATING_MINUTES`，默认 15 分钟，到点保存并正常退出。
- **熔断：** 同一网站连续失败 10 次，本次不再请求该网站。
- **解析失效检测：** 每次先查固定样本 Celeste。能打开但解析不到分数时，输出 GitHub Actions `::warning::`，跳过该来源且不覆盖缓存。
- **首次回填：** 实测每款约 2.6 秒。待查约 1 万款，全部补齐约 7–8 小时；其中现有推荐分 ≥ 40 的约 4500 款，约 3–4 小时，会优先查。只靠每天 15 分钟（约 340 款）要一个月左右，所以上线时要手动跑几次长任务。未查到的先显示“暂无评分”。

## 5. 推荐分

```python
def web_rating(r):                       # R2, R3
    if r.mc and r.mc.n >= 4:        return r.mc.score, "mc"
    if r.steam and r.steam.n >= 50: return r.steam.score, "steam"
    return None

def value(d):                            # 划算，0–100
    s  = d.pct * 0.5                                            # 0–50
    s += clamp(8 * log2(max(d.cny_regular, 1) / 40), 0, 25)     # 0–25
    s += 10 if d.is_low and hist_days >= 14 else 0              # 0–10
    return s / 85 * 100

def final(d):
    web = web_rating(d)
    if web is None:
        return min(65, deal_score(d))    # R5，现有算法不变
    s = web.score * 0.6 + value(d) * 0.4 # R1
    if web.score < 60:
        s = min(40, s)                   # R4
    return round(s, 1)
```

阈值和权重集中为 `build.py` 顶部常量。比较阈值时用未四舍五入的评分。

**今日精选（R6）：** 在现有条件（折扣 ≥ 50%、原价 ≥ 80 元、非 DLC、同款去重）上增加网上评分 ≥ 75。评分由网页单独显示，不写进推荐理由。最多 10 款，可以为 0；摘要文字同步更新。

## 6. data.json

前端按下标读取，因此新字段只能加在 `rows` 和 `cols` 末尾：

| 下标 | 字段 | 说明 |
|---|---|---|
| 16 | `web` | 网上评分，向下取整（免得 59.6 显示成 60 却按口碑差处理）；无评分为 `null` |
| 17 | `web_src` | `mc` / `steam` / 空 |
| 18 | `web_n` | 评测数 |
| 19 | `web_ref` | slug 或 appid，由前端拼成链接 |
| 20 | `web_level` | Steam 评级 1–9；媒体分为 0 |

## 7. 网页

- **评分文字：** `媒体 92 极佳 · 37 家`、`Steam 97% 好评如潮 · 13.6 万评`、`暂无评分`。
- **媒体评级：** ≥ 90 极佳，75–89 好评，60–74 一般，< 60 较差。
- **Steam 评级 9→1：** 好评如潮、特别好评、好评、多半好评、褒贬不一、多半差评、差评、特别差评、差评如潮。
- **位置：** 列表每行和今日精选都显示。
- **来源链接：** 列表整行现在是一个 `<a>`，不能再嵌套链接。需改成标题链接覆盖整行，来源链接单独放在上层，并支持键盘操作。
- **筛选排序：** 新增 `只看有评分`（默认关）和 `按网上评分`；无评分排最后，同分按推荐分。新开关与现有筛选一起保存，旧的本地设置要能正常读取。
- **空状态：** 没有精选时沿用“今天还没有精选”。
- **样式：** 遵循 `DESIGN.md`，只用 `site/tokens.css` 已有变量。
- **说明页：** 改写“推荐分”一节，写明公式、来源、封顶规则，以及评分不一定针对 Switch 版。

## 8. GitHub Actions

在“抓取折扣”和“生成网页数据”之间新增：

```yaml
- name: 更新网上评分
  continue-on-error: true
  env:
    SD_RATING_MINUTES: ${{ inputs.rating_minutes || '15' }}
  run: python -u ratings.py
```

- 手动运行时可选 15 / 60 / 150 / 300 分钟，用于补齐积压；时间上限由脚本自己控制。
- `git add` 加上 `ratings.json`；推送前先 `git pull --rebase`，避免长任务期间有新提交而推送失败。
- job 的 `timeout-minutes`：定时运行 60，手动运行 360（GitHub 上限）。
- `ratings.json` 采用先写临时文件再替换的方式保存，避免中断后损坏。
- `build.py` 在缓存缺失或损坏时按全部无评分继续。

## 9. 测试

- **单元测试：** 验收标准 1–5 的边界值；标题清理；续作数字；Demo 排除。
- **解析测试：** 使用精简的 HTML 样本，覆盖有分、无分、结构变化。
- **故障测试：** 模拟两个网站均不可用，确认仍能生成 `data.json`。
- **网页检查：** 桌面和手机宽度下检查长标题、三种评分状态、筛选组合。
- **人工核对：** 随机抽 50 款已匹配的游戏。

## 10. 实施顺序

1. ~~在 GitHub Actions 上试跑，确认两个网站不拦截机房 IP。~~ 已通过（2026-12-23，[运行记录](https://github.com/Kho10-16/switch-deals/actions/runs/51286323744)）：每个网站间隔 1 秒，Metacritic 41 次、Steam 28 次请求，没有 403 或 429。大批量回填时是否限流仍待观察。
2. ~~完成 `ratings.py`，抽样核对准确率，并测出两个来源合计的覆盖率。~~ 已完成（2026-12-24），结果见 requirement.md 的“已知限制”。
3. ~~修改 `build.py`，对比新旧推荐分前 50 名。~~ 已完成（2026-12-24）。港日区匹配到同一个评分页的算同一款，精选只留一个并显示另一区价格。
4. ~~修改网页和说明。~~ 已完成（2026-12-24）。
5. 接入每日任务（已写好，合并到 `main` 后生效），然后执行首次回填。
