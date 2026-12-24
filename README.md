# Switch 港区 / 日区 折扣推荐

每天北京时间 08:47 由 GitHub Actions 自动抓取港区、日区 eShop 折扣，换算成人民币和马币，发布到 GitHub Pages。

- `fetch.py` 抓取价格（港区：价格 API + nsuid 目录；日区：search.nintendo.jp）
- `ratings.py` 查 Metacritic 媒体分和 Steam 好评率，缓存在 `ratings.json`；匹配错了在 `ratings_override.json` 里改（写法见文件开头的说明）
- `build.py` 打推荐分（口碑 60% + 划算 40%，规则见 `spec.md`）、繁转简、套用 `names_zh.json` 日区译名、自动挑今日精选，输出 `site/data.json`
- 网页样式按 `DESIGN.md`（Canted Carousel）实现，颜色、字阶、间距统一在 `site/tokens.css`
- 手动运行：Actions → 每日更新折扣 → Run workflow；补齐评分时把时间上限选长一点
- 测试：`python -m unittest tests.test_build tests.test_ratings`
