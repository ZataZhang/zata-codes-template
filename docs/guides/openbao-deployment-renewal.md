# OpenBao 部署令牌自动续期

适用于由 Dokploy 读取 OpenBao KV、部署主机使用 systemd 的 Linux 环境。脚本独立于应用容器与开发者电脑。它只续期部署身份，不改变 KV 内容或业务密钥。

## 身份与周期

每个应用、环境单独创建受限 AppRole。只放行所需的运行时路径和令牌自身查询、续期，配合网络访问限制。使用一次性短效 SecretID 换取可续期的 service token。示例设置为 30 天周期（`token_period=2592000`），不设置额外的显式最大寿命。签发后确认实际 period、renewable、授权范围与返回的 TTL，不能仅凭角色配置判断。完整规则见 [OpenBao 周期令牌](https://openbao.org/docs/concepts/tokens/#periodic-tokens)。

每天续期一次。连续 30 天未续期、显式撤销或另设硬性上限都会使令牌失效。每 90 天提醒管理员轮换，提醒日期不参与续期判断。不要用 root 或运维账号作为定时任务的身份。

## 安装与验证

在支持 `LoadCredentialEncrypted` 的主机上，安装系统 Python 3、可信 CA 和 systemd-creds。从仓库根目录以管理员身份执行。示例实例名为 `example-test-dokploy`，首次安装前检查同名文件，已有共享实例时先核对版本。

```bash
install -D -m 0644 scripts/shared/secrets/renew_openbao.py /usr/local/lib/openbao-renew/renew_openbao.py
install -m 0644 scripts/shared/secrets/openbao-renew@.{service,timer} /etc/systemd/system/
install -d -m 0755 /etc/openbao-renew
install -d -m 0700 /etc/credstore.encrypted
printf '%s\n' BAO_ADDR=https://bao.example.org MIN_TTL_SECONDS=2505600 > /etc/openbao-renew/example-test-dokploy.conf
systemctl daemon-reload
```

把新令牌的原始字节从受控的签发进程管道送入以下命令的标准输入。不要在参数、环境文件、版本库或日志中保存令牌。使用主机密钥加密时仍需保护 root 权限与主机备份，重建主机后重新签发。

```bash
systemd-creds encrypt --with-key=host --name=token - /etc/credstore.encrypted/example-test-dokploy
systemctl start openbao-renew@example-test-dokploy.service
journalctl -u openbao-renew@example-test-dokploy.service -n 8 --no-pager
systemctl enable --now openbao-renew@example-test-dokploy.timer
systemctl list-timers openbao-renew@example-test-dokploy.timer
```

确认首次续期返回足够长的 TTL，使用同一枚新令牌执行 Dokploy Provider 连接测试，保存后再次验证。确认能读取目标路径再撤销旧身份。轮换时为新凭据使用独立临时实例验证，切换失败保留原实例，切换成功后清理旧实例并更新告警基准。

## 监控与故障处理

每日 UTC 02:00 起随机延迟最多 10 分钟执行。失败后间隔 30 分钟重试，12 小时内最多启动四次。将单元失败、定时器停用、最近 36 小时没有成功记录接入独立告警。成功日志仅包含 `renewed_at` 和 `ttl_seconds`。测试告警时用隔离实例，避免撤销正在使用的凭据。若网络故障，恢复连接后重新启动续期服务并核对 TTL。已失效的令牌须重新签发。

运行中的容器通常仍能使用部署时注入的配置。部署凭据失效会阻断下一次读取，站点能够访问不能证明下一次部署能成功。
