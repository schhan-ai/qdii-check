# QDII Daily Monitor

每日汇总纳斯达克、标普 500 相关 QDII 基金的公开额度、收益、费率、跟踪误差，并生成手机可访问网页。

## 免费托管方案

Railway 试用到期后会停止服务。当前推荐使用 GitHub Pages：

- 不依赖本机开机。
- 不需要付费。
- 手机打开静态网页，速度稳定。
- GitHub Actions 每天北京时间 09:15 自动重新采集并发布。
- 也可以在 GitHub Actions 页面手动触发刷新。

项目已包含工作流：

```text
.github/workflows/publish-pages.yml
```

部署后访问地址通常是：

```text
https://<github用户名>.github.io/<仓库名>/
```

## 本地生成

```powershell
python -m qdii_alert.run_daily --notify-channel none --web-output data/web --no-send
```

输出：

- `data/web/index.html`
- `data/web/report.json`
- `data/web/style.css`
- `data/web/app.js`

## 数据与安全

- 不登录支付宝。
- 不读取或保存支付宝 Cookie。
- 不采集手机号、身份证、支付信息。
- 默认不发送 Server 酱通知。
- 外部请求只允许访问 `config/funds.yaml` 中列出的公开数据域名。
- 发布到 Pages 的只有 `data/web` 静态页面，不上传 `data/state.json`、日志、本地工具或密钥。
- 页面包含 CSP、`X-Content-Type-Options`、`Referrer-Policy`、`Permissions-Policy`、`X-Frame-Options` 等安全头配置。

## 测试

```powershell
python -m unittest discover -s tests -v
```
