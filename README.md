云编译7981固件
（p3terx 2024新版 基于ubuntu22.04）

360T7 / JCG Q30 PRO 主路由固件，含 DDNS 等模块（用最新源码编译）。

CMCC-A10(ZN-M5) 极简AP固件。


237大佬源码网址:
[[https://github.com/padavanonly/immortalwrt-mt798x-24.10](https://github.com/padavanonly/immortalwrt-mt798x-6.6)]

【24.10 版本强烈推荐 6.6内核！各方面表现都优于 5.4内核。5.4技术过于老旧。】  
【24.10 6.6内核的源码要改 a10-stock dts 代码才能在h大uboot下正常启动，详见 https://github.com/ATang007ZH/immortalwrt-mt798x-6.6 改动】


使用p3terx云编译模板
**English** | [中文](https://p3terx.com/archives/build-openwrt-with-github-actions.html)

----------------------------------------------------------------
config配置文件，建议采用本地生成。可装linux或者Windows下装wsl，按照官方编译步骤操作。

----------------------------------------------------------------
注意，新建的repositories ，要修改权限（原来只读，改成读写权限）。

Settings，Actions，General，右侧栏拉到最下面，	Workflow permissions，勾选 Read and write permissions

----------------------------------------------------------------
**各版本独立构建入口**：`build24.10-6.6-360t7.yml`（24.10）、`build24.10-6.6-base-360t7.yml`（24.10 Base）、`build25.12-360t7.yml`（25.12.x）。它们分别选择独立配置；25.12 workflow 本身只上传 CI artifact（按 GitHub 默认保留期 90 天过期），25.12 固件另在 Releases 中以 `25.12-` 开头的标签手动发布：`25.12-2026.11.30` 是已在设备上验证的镜像，`25.12-2026.12.01` 是此前的构建（Wi-Fi flowtable 修复、nlbwmon），`25.12-2026.12.01-2` 是 `main` 的最新构建（另含 tailscaled 日志过滤，并去掉 dawn、realtek-poe 采集项），各自附带 sha256。24.10 的自动清理只处理以年份开头的日期标签（如 `2026.11.30-1024`）的 Release，不会删除 25.12 的 Release。25.12 workflow 可在 Actions 页面对 `main` 手动触发（`workflow_dispatch`）。

**360T7 25.12 镜像升级警告：禁止强制升级（`-F`）。** 25.12 镜像已于 2026-12-01 在 360T7 上实机验证。本仓库的 25.12 镜像保留原厂分区布局，适配现有的 hanwckf 引导程序（NMBM，UBI 卷 kernel/rootfs）：产物是 sysupgrade tar（`*-squashfs-sysupgrade.bin`），不是官方 FIT 布局（`.itb`、fit UBI 卷），不包含也不需要写入引导程序。从 24.10 升级时必须不保留设置（`sysupgrade -n`），刷写前先在路由器上用 `sysupgrade -T` 检查镜像，并准备好 U-Boot Web 恢复和 24.10 回退镜像。不要在这台设备上刷官方 ImmortalWrt 360T7 的 `.itb` 镜像（当前引导程序无法启动它）或官方引导程序。

其他已确认兼容的固件跨版本更新时，不要保存设置。

刷写完新固件后，记得先清理浏览器缓存，再访问路由器进行设置。
