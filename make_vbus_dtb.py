#!/usr/bin/env python3
"""Patch the Armbian rk3399pro-firefly-aioc DTS so the fusb302 TCPM can
control Type-C VBUS through GPIO4_C5.

Wiring verified against the official Ubuntu 20.04 DTB that ships for this
board (AIO-RK3399PROC...img):
    fusb30x@22 { vbus-5v-gpios = <&gpio4 21 GPIO_ACTIVE_LOW>; }
and experimentally on the board: driving GPIO4_C5 high makes the fusb302
report VBUS_OK, driving it low makes VBUS_OK disappear.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE / "base.dts"
OUT_DTS = HERE / "rk3399pro-firefly-aioc-vbus.dts"
OUT_DTB = HERE / "rk3399pro-firefly-aioc-vbus.dtb"


def replace_once(text: str, old: str, new: str, tag: str) -> str:
    count = text.count(old)
    if count != 1:
        sys.exit(f"[{tag}] expected exactly 1 match, found {count}")
    return text.replace(old, new)


text = BASE.read_text()

# 1) pinctrl group: GPIO4_C5 as plain GPIO, no pull (matches official DTS).
usb2_block = """\t\tusb2 {

\t\t\thost-vbus-drv {
\t\t\t\trockchip,pins = <0x02 0x02 0x00 0xbf>;
\t\t\t\tphandle = <0xc8>;
\t\t\t};
\t\t};
"""
usb3_block = usb2_block + """
\t\tusb3 {

\t\t\thost_typec: host-typec {
\t\t\t\trockchip,pins = <0x04 0x15 0x00 0xbf>;
\t\t\t};
\t\t};
"""
text = replace_once(text, usb2_block, usb3_block, "pinctrl usb3")

# 2) fixed regulator for the Type-C 5V load switch (GPIO4_C5, active high).
#    Deliberately NOT always-on / boot-on: TCPM owns the enable and must be
#    able to keep VBUS off so its source-attach (vSafe0V) check passes.
vcc5v0_sys_block = """\tregulator-vcc5v0-sys {
\t\tcompatible = "regulator-fixed";
\t\tregulator-name = "vcc5v0_sys";
\t\tregulator-always-on;
\t\tregulator-boot-on;
\t\tregulator-min-microvolt = <0x4c4b40>;
\t\tregulator-max-microvolt = <0x4c4b40>;
\t\tphandle = <0x84>;
\t};
"""
vbus_typec_block = vcc5v0_sys_block + """
\tvbus_typec: regulator-vbus-typec {
\t\tcompatible = "regulator-fixed";
\t\tenable-active-high;
\t\tgpio = <0x12e 0x15 0x00>;
\t\tpinctrl-names = "default";
\t\tpinctrl-0 = <&host_typec>;
\t\tregulator-name = "vbus_typec";
\t\tregulator-min-microvolt = <0x4c4b40>;
\t\tregulator-max-microvolt = <0x4c4b40>;
\t\tvin-supply = <0x84>;
\t};
"""
text = replace_once(text, vcc5v0_sys_block, vbus_typec_block, "vbus regulator")

# 3) Point the fusb302 TCPC at the controllable regulator instead of the
#    always-on 5V rail.
old_vbus = "\t\t\tvbus-supply = <0x84>;\n"
new_vbus = "\t\t\tvbus-supply = <&vbus_typec>;\n"
text = replace_once(text, old_vbus, new_vbus, "fusb302 vbus-supply")

# 4) dwc3_0 (Type-C) must be a host.  It has neither usb-role-switch nor the
#    vendor extcon, so with dr_mode="otg" the OTG block never gets an ID/role
#    event and stays in PRTCAPDIR=OTG: xHCI registers but sees no devices.
#    This matches the upstream Pinebook Pro setup (Type-C VBUS/CC handled by
#    the fusb302 TCPM, DWC3 fixed to host).
old_dr = """\t\t\tclock-names = "ref", "bus_early", "suspend";
\t\t\tdr_mode = "otg";
\t\t\tphys = <0x33 0x34>;"""
new_dr = """\t\t\tclock-names = "ref", "bus_early", "suspend";
\t\t\tdr_mode = "host";
\t\t\tphys = <0x33 0x34>;"""
text = replace_once(text, old_dr, new_dr, "dwc3_0 dr_mode")

OUT_DTS.write_text(text)
print(f"wrote {OUT_DTS}")

subprocess.run(
    ["dtc", "-I", "dts", "-O", "dtb", "-o", str(OUT_DTB), str(OUT_DTS)],
    check=True,
)
print(f"wrote {OUT_DTB}")
