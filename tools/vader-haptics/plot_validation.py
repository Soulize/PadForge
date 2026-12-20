"""Plot triangle command tracking and independent input traces from compare.py."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager
import matplotlib.pyplot as plt
import numpy as np

from compare import TRIANGLES, read_wave, reference, traces, triangle_level

NAVY, PREVIOUS, CURRENT, PURPLE = "#23394d", "#c28537", "#007c80", "#75549d"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--out", required=True, type=Path, help="Directory for both PNGs")
    parser.add_argument("--assist-data", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    fonts = {f.name for f in font_manager.fontManager.ttflist}
    cjk = next((f for f in ("Noto Sans CJK SC", "Noto Sans CJK JP") if f in fonts), None)
    if cjk:
        plt.rcParams["font.family"] = [cjk, "DejaVu Sans"]
    def tr(zh, en):
        return zh if cjk else en
    def setup(title, subtitle, panels):
        fig, axes = plt.subplots(panels, 1, figsize=(9.4, panels*2.05 + 1.25))
        fig.subplots_adjust(left=.10, right=.97, bottom=.063, top=.90, hspace=.75)
        fig.suptitle(title, x=.10, y=.971, ha="left", weight="bold", color=NAVY, fontsize=19)
        fig.text(.10, .932, subtitle, color=NAVY, fontsize=10)
        for ax in axes:
            ax.spines[["top","right"]].set_visible(False)
            ax.spines[["bottom","left"]].set_color("#a8babd")
            ax.grid(axis="y", color="#dbe4e4", linewidth=.6)
            ax.tick_params(labelsize=8, colors=NAVY)
        return fig, axes
    def lines(ax, name, side=0, triangle=False):
        old, new = (traces(args.data/f"{name}-12ms-{version}.csv") for version in ("before","after"))
        ms = np.arange(len(new))
        samples = read_wave(args.data/(name+".wav"))
        if triangle:
            target = [255*triangle_level(name,t)/np.sqrt(2) for t in ms]
        else:
            target = np.asarray(reference(samples,len(ms))[side][1])*255
        key = ("grip_left","grip_right")[side]
        ax.plot(ms, target, color=NAVY, lw=1.5, label=tr("输入包络","Input envelope"))
        ax.step(ms, [r[key] for r in old], where="post", color=PREVIOUS, ls="--", lw=1.1, label=tr("上一版 HID","Previous HID"))
        ax.step(ms, [r[key] for r in new], where="post", color=CURRENT, lw=1.65, label=tr("优化后 HID","Updated HID"))
        ax.set_ylabel(tr("强度 / 255","Level / 255"), fontsize=9)
        return samples
    def title(ax, text):
        ax.set_title(text, loc="left", fontsize=11, weight="bold", color=NAVY, pad=4)
    def legend(ax):
        ax.legend(loc="upper right", ncols=3, fontsize=8, frameon=False)
    fig,axes = setup(tr("黑武士 5 Pro：渐强、渐弱与恒幅振动","Vader 5 Pro: crescendos, fades and steady carriers"),
        tr("12 ms 回调，逐毫秒读取四马达 HID 报告。三角目标取载波理论有效值。","12 ms callbacks. Per-millisecond HID capture. Triangle target: analytical carrier RMS."),5)
    for ax,(name,zh,en) in zip(axes,(
        ("triangle-fast","22 ms 上升 / 22 ms 下降 · 240 Hz","22 ms rise / 22 ms fall · 240 Hz"),
        ("triangle-slow","190 ms 上升 / 190 ms 下降 · 200 Hz","190 ms rise / 190 ms fall · 200 Hz"),
        ("triangle-weak","弱振动 · 峰值 8.11 格 · 162 Hz","Weak ramp · 8.11-count peak · 162 Hz"),
        ("triangle-asymmetric","31 ms 上升 / 113 ms 下降 · 125 Hz","31 ms rise / 113 ms fall · 125 Hz"))):
        lines(ax,name,triangle=True)
        start,up,down,peak,_=TRIANGLES[name]
        ax.set(xlim=(start-7,start+up+down+8), ylim=(-.03*peak*181,peak*181*1.18))
        title(ax,tr(zh,en));legend(ax)
    ax=axes[-1]
    for revision,color,style,label in (("before",PREVIOUS,"--",tr("上一版 HID","Previous HID")),("after",CURRENT,"-",tr("优化后 HID","Updated HID"))):
        data=traces(args.data/f"jittered-steady-12ms-{revision}.csv")
        ax.step([r["ms"] for r in data],[r["grip_left"] for r in data],where="post",lw=1.6,ls=style,color=color,label=label)
    ax.axhline(.60*255/np.sqrt(2),lw=1.3,ls=":",color=NAVY,label=tr("理论有效值","Analytical RMS"))
    ax.set(xlim=(45,160),ylim=(96,121),ylabel=tr("强度 / 255","Level / 255"),xlabel=tr("时间（ms）","Time (ms)"))
    title(ax,tr("200 Hz 恒幅音：回调间隔含抖动","Constant 200 Hz tone with callback jitter"));legend(ax)
    fig.savefig(args.out/"PadForge-Vader5Pro-Ramps.png",dpi=165);plt.close(fig)
    fig,axes=setup(tr("真实触觉输入：原始音频与四马达输出","Independent haptic inputs and four-motor output"),
        tr("原始 PCM 保留正负相位。以下强度曲线以 3 ms 有效值为参考，按相同时间轴叠加。","Signed PCM and a centered 3 ms RMS reference. Traces share one clock."),5)
    name="external-Jellybit-footsteps"
    raw=np.frombuffer(read_wave(args.data/(name+".wav")),dtype="<i2").reshape(-1,4)/32768
    ax=axes[0]; t=np.arange(len(raw))/48
    ax.plot(t,raw[:,2],color=NAVY,lw=.85,label=tr("左触觉声道","Left actuator"))
    ax.plot(t,raw[:,3],color=PURPLE,lw=.75,label=tr("右触觉声道","Right actuator"))
    ax.set(xlim=(0,140),ylim=(-1.04,1.04),ylabel="PCM")
    title(ax,tr("Jellybit · 脚步：作者四声道 WAV 的两个触觉声道","Jellybit footsteps: two actuator channels of the author's quad WAV"));legend(ax)
    ax=axes[1];lines(ax,name);ax.set(xlim=(0,140),ylim=(-4,185))
    title(ax,tr("同一脚步 · 左握把原始包络与发送的马达强度","Same footstep: input envelope and left-grip command"));legend(ax)
    ax=axes[2];lines(ax,"external-Cluster-Nyatoh");ax.set(xlim=(1050,1250))
    title(ax,tr("实测木材表面：Nyatoh · Z 轴扫描加速度","Measured Nyatoh wood: Z-axis scan acceleration"));legend(ax)
    ax=axes[3];data=lines(ax,"external-Koshisan-haptics_test")
    # Choose the highest-energy 180 ms window of this independent test to display.
    raw=np.frombuffer(data,dtype="<i2").reshape(-1,4)[:,2].astype(float)
    n=len(raw)//(48*180); i=int(np.argmax(np.mean(raw[:n*48*180].reshape(n,-1)**2,axis=1)))
    ax.set(xlim=(i*180,(i+1)*180))
    title(ax,tr("koshisan · 公开 DualSense 播放测试 WAV · 左握把","koshisan: published DualSense playback test WAV, left grip"));legend(ax)
    ax=axes[4]
    if args.assist_data:
        d=traces(args.assist_data/"external-Jellybit-clang-12ms-after.csv")
        for key,color,style,txt in (("grip_left",NAVY,"-",tr("左握把","L grip")),("grip_right",CURRENT,"-",tr("右握把","R grip")),
                ("trigger_left",PREVIOUS,"--",tr("左扳机","L trigger")),("trigger_right",PURPLE,"--",tr("右扳机","R trigger"))):
            ax.step([r["ms"] for r in d],[r[key] for r in d],where="post",color=color,ls=style,lw=1.4,label=txt)
        ax.set(xlim=(0,120));title(ax,tr("Jellybit · 金属敲击：开启高频扳机辅助后的四路 HID 输出","Jellybit metal impact: four HID commands with spectral trigger assist"))
        ax.legend(loc="upper right",ncols=4,fontsize=8,frameon=False)
    else:
        lines(ax,"external-Cluster-Towada");ax.set(xlim=(1050,1250))
        title(ax,tr("实测十和田石表面 · Z 轴扫描加速度","Measured Towada stone: Z-axis scan acceleration"));legend(ax)
    ax.set(xlabel=tr("时间（ms）","Time (ms)"),ylabel=tr("强度 / 255","Level / 255"))
    fig.savefig(args.out/"PadForge-Vader5Pro-Independent-Inputs.png",dpi=165);plt.close(fig)


if __name__=="__main__":
    main()
