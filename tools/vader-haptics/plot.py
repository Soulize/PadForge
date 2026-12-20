"""Render the simulated PCM/HID overlay from compare.py outputs (Matplotlib required)."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from compare import read_wave, reference, traces


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("data", type=Path)
    args.add_argument("--out", required=True, type=Path)
    args.add_argument("--callback", default=12, type=int)
    args.add_argument("--clip", default="reference")
    args.add_argument("--assist-data", type=Path, help="Optional separate trigger-assist replay.")
    opt=args.parse_args()
    fonts={f.name for f in font_manager.fontManager.ttflist}
    cn=next((f for f in ("Noto Sans CJK SC","Noto Sans CJK JP") if f in fonts), None)
    if cn: plt.rcParams["font.family"]=[cn,"DejaVu Sans"]
    def title(zh,en): return zh if cn else en
    ref=read_wave(opt.data/(opt.clip+".wav"))
    name=f"{opt.clip}-{opt.callback}ms"
    old, new = [traces(opt.data/f"{name}-{version}.csv") for version in ("before","after")]
    sig=reference(ref,len(new))
    limit=len(sig[0][0])/48
    times=list(range(len(new)))
    fig,axes=plt.subplots(6,1,figsize=(8.3,12.3),gridspec_kw={"height_ratios":[1,1,1,1,.8,.65]})
    fig.subplots_adjust(left=.10,right=.97,top=.885,bottom=.075,hspace=.68)
    navy,amber,teal,violet="#20344B","#A45921","#007A6B","#8555A6"
    fig.suptitle(title("黑武士 5 Pro：触觉音频与马达指令","Vader 5 Pro: haptic PCM and motor commands"),
                 x=.10,y=.975,ha="left",fontsize=21,fontweight="bold",color=navy)
    fig.text(.10,.921,title("软件回放  ·  48 kHz 双声道触觉轨  ·  每 1 ms 轮询  ·  直接读取 HID 报告",
             "Software replay  ·  48 kHz haptic stereo  ·  1 ms poll  ·  actual HID report bytes"),fontsize=10,color="#475969")
    for ax in axes:
        ax.spines[["top","right"]].set_visible(False)
        ax.spines[["left","bottom"]].set_color("#B8C2C9")
        ax.tick_params(labelsize=8,color="#A8B2B9",labelcolor=navy)
        ax.grid(axis="y",lw=.55,color="#DDE4E7")
        ax.set_axisbelow(True)
    def heading(ax,text):
        ax.set_title(text,loc="left",fontsize=11,color=navy,fontweight="bold",pad=6)
    def legend(ax, handles=None, pos="upper right"):
        if handles: ax.legend(handles=handles,loc=pos,ncol=3,frameon=False,fontsize=7)
        else: ax.legend(loc=pos,ncol=3,frameon=False,fontsize=7)
    ax=axes[0]; heading(ax,title("输入：原始有符号 PCM","Input: original signed PCM"))
    x=[i/48 for i in range(len(sig[0][0]))]
    for (signed,_),color,label in zip(sig,(teal,violet),(title("左","Left"),title("右","Right"))):
        ax.plot(x,signed,color=color,lw=.70,alpha=.85,label=label)
    ax.set(xlim=(0,limit),ylim=(-1,1),ylabel="PCM");legend(ax)
    labels=(title("源 RMS","Source RMS"), title("原分支","Original"), title("优化后","Candidate"))
    handles=[Line2D([0],[0],color=c,lw=2,linestyle=ls,label=l) for c,ls,l in zip((navy,amber,teal),("-","--","-"),labels)]
    def envelope(ax,side,xlim):
        motor=("grip_left","grip_right")[side]
        ax.plot(times,[v*255 for v in sig[side][1]],color=navy,lw=1.45)
        ax.step(times,[r[motor] for r in old],where="post",color=amber,ls="--",lw=1.55)
        ax.step(times,[r[motor] for r in new],where="post",color=teal,lw=1.65)
        ax.set_xlim(*xlim);ax.set_ylim(bottom=-4);ax.set_ylabel(title("级 / 255","of 255"),fontsize=8)
    for side,ax in enumerate(axes[1:3]):
        heading(ax,title(("左握把","右握把")[side]+"：目标幅值与实际写入",("Left grip","Right grip")[side]+": target and HID output"))
        envelope(ax,side,(0,limit));legend(ax,handles)
    ax=axes[3]
    heading(ax,title("左握把局部：相邻两次轻触","Left grip detail: consecutive taps")
            if opt.clip=="reference" else title("左握把局部波形","Left grip detail"))
    envelope(ax,0,(54,81) if opt.clip=="reference" else (0,min(80,limit)))
    if opt.clip=="reference": ax.set_ylim(-3,85)
    legend(ax,handles)
    ax=axes[4]
    suffix=f"abrupt-end-{opt.callback}ms-"
    end_old=traces(opt.data/(suffix+"before.csv"))
    end_new=traces(opt.data/(suffix+"after.csv"))
    cutoff=len(read_wave(opt.data/"abrupt-end.wav"))//384
    ax.axvline(cutoff,color=navy,lw=1,label=title("PCM 停止","PCM ends"))
    for table,color,style,label in ((end_old,amber,"--",labels[1]),(end_new,teal,"-",labels[2])):
        ax.step([r["ms"] for r in table],[r["grip_left"] for r in table],where="post",
                color=color,ls=style,lw=1.6,label=label)
    explicit=traces(opt.data/f"explicit-end-{opt.callback}ms-after.csv")
    ax.step([r["ms"] for r in explicit],[r["grip_left"] for r in explicit],where="post",
            color=violet,ls=":",lw=1.4,label=title("优化后 · 关闭事件","New · close event"))
    heading(ax,title("音频流突然中断：最后一个回调仍有持续振动",
                     "Abrupt stream end: a tone is active in the final callback"))
    ax.set(xlim=(cutoff-8,cutoff+53),ylim=(-5,178),ylabel=title("级 / 255","of 255"))
    legend(ax)
    ax=axes[5]
    if opt.assist_data:
        heading(ax,title("两路扳机：同一段音频，启用或关闭高频辅助",
                         "Trigger channels: same PCM with and without spectral assist"))
        assist=traces(opt.assist_data/f"{name}-after.csv")
        for key,c,label in (("trigger_left",teal,title("辅助开 · 左","Assist on · L")),
                            ("trigger_right",violet,title("辅助开 · 右","Assist on · R"))):
            ax.step(times,[r[key] for r in assist],where="post",lw=1.3,color=c,label=label)
        ax.step(times,[max(r["trigger_left"],r["trigger_right"]) for r in new],where="post",
                color=navy,lw=1.2,ls="--",label=title("辅助关 · 左右","Assist off · L/R"))
    else:
        heading(ax,title("两路扳机：高频辅助关闭","Trigger channels: assist disabled"))
        for key,c,label in (("trigger_left",teal,title("左扳机","Left trigger")),
                            ("trigger_right",violet,title("右扳机","Right trigger"))):
            ax.step(times,[r[key] for r in new],where="post",lw=1.2,color=c,label=label)
    ax.set(xlim=(0,limit),ylim=(-1,max(5,ax.get_ylim()[1])),xlabel=title("时间（ms）","Time (ms)"),
           ylabel=title("级 / 255","of 255"));legend(ax)
    fig.text(.10,.022,title(f"参考线：3 ms RMS × 255。音频回调 {opt.callback} ms，横轴未做时间平移。纵轴表示数字指令强度。",
        f"Reference: 3 ms RMS × 255. {opt.callback} ms callbacks, no time alignment. The vertical scale shows digital command intensity."),
        fontsize=8,color="#475969")
    fig.savefig(opt.out,dpi=175,facecolor="white")
    plt.close(fig)


if __name__=="__main__":
    main()
