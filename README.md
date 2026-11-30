AIO-3399ProC设备信息
带壳整机名称：EC-A3399ProC
开发板名称: AIO-3399ProC
芯片型号：RK3399pro

# AIO-3399ProC (RK3399Pro, Firefly) Armbian Type-C 不识别外设 —— DTB 修复

Armbian Type-C USB fix for the Firefly AIO-3399ProC board: patched DTB
(missing Type-C VBUS regulator + DWC3 stuck in OTG limbo) plus build & install
scripts. English summary at the bottom.

系统:Armbian 26.11.0, 内核 6.18.63-ophub, DTB `rk3399pro-firefly-aioc.dtb`
启动介质:TF 卡(eMMC 上保留官方 Ubuntu20.04,用于 A/B 对比)

## 现象

Type-C 口插外设及U盘完全无反应,内核零 USB 事件;USB-A 口正常。

## 根因(两层,均在 Armbian 的 DTS 里)

对照官方固件 DTB(`/i2c@ff3e0000/fusb30x@22`,见 `official-aioc.dts`)核实,
mainline 的 `rk3399pro-firefly-aioc.dts` 对 Type-C 是"半成品":

1. **Type-C VBUS 5V 使能脚整个丢失**
   - 板上硬件:fusb302 的 VBUS 5V 负载开关使能 = **GPIO4_C5**(官方 DTB
     `vbus-5v-gpios = <&gpio4 21 GPIO_ACTIVE_LOW>` + pinctrl `usb3/host-typec`)。
   - Armbian DTS 没有这个 GPIO,却把 fusb302 的 `vbus-supply` 错接到
     常开不可控的 `vcc5v0_sys`(PMIC SWITCH_REG1)。
   - 结果:TCPM 请求 `vbus:=1` 后端口始终无 5V,480ms 超时退回,无限循环,
     内核零事件(U 盘根本没电)。
   - 实测极性:GPIO4_C5 **拉高 = VBUS 输出**(fusb302 立刻报 VBUS_OK)。

2. **DWC3 卡死在 OTG 悬空态**
   - `usb@fe800000/usb@fe800000`(Type-C) `dr_mode = "otg"`,但 DTS 里既没有
     `usb-role-switch`/connector endpoint(官方 DTS 用的是 vendor extcon 方案)。
   - dwc3 的 OTG 状态机拿不到 ID/角色事件 → `PRTCAPDIR=3 (OTG)`,
     xHCI 虽注册了,但端口永远不工作。
   - 修复:`dr_mode = "host"`(与上游 Pinebook Pro 同款做法,
     VBUS/CC 由 fusb302 TCPM 管,数据口固定 host)。

## 修复内容(make_vbus_dtb.py 对运行 DTS 的 4 处修改)

1. 新增固定 regulator(**不设 always-on!** 否则 TCPM 的 vSafe0V 源端检测被
   常开 VBUS 卡死,重蹈 LeeZ P710 的坑):
```dts
vbus_typec: regulator-vbus-typec {
    compatible = "regulator-fixed";
    enable-active-high;
    gpio = <&gpio4 21 GPIO_ACTIVE_HIGH>;   /* GPIO4_C5, 实测高=输出5V */
    pinctrl-0 = <&host_typec>;             /* usb3/host-typec, pull-none */
    regulator-name = "vbus_typec";
    regulator-min-microvolt = <5000000>;
    regulator-max-microvolt = <5000000>;
    vin-supply = <0x84 /*vcc5v0_sys*/>;
};
```
2. fusb302 `vbus-supply = <&vbus_typec>;`(原来错接 `<0x84>` vcc5v0_sys)
3. dwc3_0 `dr_mode = "otg" → "host"`
4. pinctrl 新增 `usb3/host-typec { rockchip,pins = <4 21 0 pull-none>; }`

## 验证结果

- fusb302 device ID 0x81,I2C/中断正常;CC 正常识别插入设备(Rd)。
- `vbus_typec` regulator 由 TCPM 控制启停;60s usb2phy bvalid 中断监测 0 掉电。
- **USB2 设备 Type-C 两个插向都稳定枚举**(实测含 reverse 方向)。

## ⚠️ USB3-only 设备在 Type-C 上仍会掉线 —— 硬件问题,与本修复无关

用 Lexar RW330(USB3-only,无 USB2 模式)实测:

| 环境 | Type-C 原方向(CC2) | Type-C 反方向(CC1) | USB3.0 Type-A 口 |
|---|---|---|---|
| Armbian mainline | 枚举成功→每~30s reset→掉线 | 不通(mainline 无极性翻转) | ✅ 134MB/s 稳 |
| **官方 Ubuntu vendor 4.4** | **同样 16 次 reset、掉线** | **✅ 零 reset、88.5MB/s 稳** | ✅ 稳 |

- A/B 实测方法:板子 TF 卡启动 Armbian,eMMC 里留着官方系统
  (`mmcblk2p7` LABEL="Ubuntu20.04"),拔 TF 卡上电即进官方系统对比。
- 结论:**Type-C 连接器两组 SS 数据对信号质量不对称**(一组边缘、一组正常),
  vendor 内核靠极性翻转能用上好的一组;mainline 无 extcon/极性支持,
  永远用差的一组 → USB3-only 设备必然不稳。与本次修复无关,
  官方系统同样复现(不是"官方没问题")。

【建议:】- Type-C接口只有CC1面稳定可以使用，使用设备时找出稳定的那一面标记好，以后一直朝此面插入使用即可;
【建议:】- Type-C接口只有CC1面稳定可以使用，使用设备时找出稳定的那一面标记好，以后一直朝此面插入使用即可;
【建议:】- Type-C接口只有CC1面稳定可以使用，使用设备时找出稳定的那一面标记好，以后一直朝此面插入使用即可。
  

## 使用

```bash
# 1. 重新生成 DTB(可选,仓库里已有编译好的)
python3 -I make_vbus_dtb.py

# 2. 刷到板子(内核升级后 dtb 目录更新,重跑即可)
./install_dtb.sh <板子IP> <root密码>
```

⚠️ 内核升级会生成新的 dtb 目录覆盖本 DTB,重跑 `install_dtb.sh` 即可;
若新内核 DTS 有其它变化,按 `make_vbus_dtb.py` 的 4 处修改对新 dtb
反编译出的 dts 重新打补丁再编译。

## 文件

| 文件 | 说明 |
|---|---|
| `README.md` | 本文档 |
| `make_vbus_dtb.py` | 从 `base.dts` 打补丁并编译 DTB(可重复执行) |
| `install_dtb.sh` | 一键重刷脚本(内核升级后用) |
| `rk3399pro-firefly-aioc-vbus.dtb` | 修复版 DTB(md5 6a8f4538ed354a9e302b9beb70074a5f) |
| `rk3399pro-firefly-aioc-vbus.dts` | 修复版 DTB 对应的设备树源码 |
| `base.dts` | 原版 Armbian DTB 反编译源(未修改) |
| `official-aioc.dts` | 官方固件 DTB 反编译源(GPIO/接线权威参考) |

---

## English summary

Firefly AIO-3399ProC (RK3399Pro) Armbian: the Type-C port enumerates nothing
because the mainline DTS (a) points `fusb302`'s `vbus-supply` at the always-on
`vcc5v0_sys` rail instead of the real VBUS 5V load-switch enable (GPIO4_C5,
per the vendor DTB), and (b) leaves dwc3_0 in `dr_mode = "otg"` with no role
switch, so the OTG block never picks a role (`PRTCAPDIR=3`) and xHCI never sees
devices. The patched DTB adds a TCPM-controlled `regulator-fixed` for Type-C
VBUS (deliberately **not** always-on — an always-on VBUS blocks the TCPM
source-attach vSafe0V check) and switches dwc3_0 to `dr_mode = "host"`.
USB2 devices then work reliably on Type-C in both orientations. USB3-only
devices remain unstable on this board's Type-C regardless of the kernel
(reproduced on the vendor Ubuntu 4.4 kernel; A/B tested by booting the stock
system from eMMC) — one SS lane pair has marginal signal; use the USB3.0
Type-A port for those. Debugging notes that made this tractable are embedded
in the commit history / README above (fusb302/tcpm debugfs logs, xHCI PORTSC
via /dev/mem, dwc3 GCTL PRTCAPDIR, gpiolib debugfs).
