#!/bin/bash
# mk.sh IN OUT K — версия ролика для клиента автопостинга со стилем K (0..10).
# Стиль: тизер-хук 0.7 с (кадр развязки), цвет, кадр, рамка, полоса прогресса, темп. K=0 — стиль первой партии (09.12.2026).
set -e
IN=$1; OUT=$2; K=${3:-0}
read COL SAT CON GAM RS BS ZW TP TEMPO BAR <<< $(python3 - "$K" <<'PY'
import sys
k = int(sys.argv[1]) % 11
S = [  # рамка, насыщ., контраст, гамма, красный, синий, ширина кадра, точка тизера, темп, полоса
 ("E8B84A", 1.18, 1.07, 0.97,  0.03, -0.03, 1118, 0.58, 1.05, "b"),
 ("28DC8C", 1.10, 1.05, 1.00, -0.02,  0.02, 1104, 0.50, 1.04, "t"),
 ("4AA3FF", 1.12, 1.09, 0.96, -0.03,  0.04, 1130, 0.66, 1.06, "b"),
 ("FF5A6E", 1.22, 1.06, 0.98,  0.04, -0.01, 1110, 0.45, 1.03, "t"),
 ("B47CFF", 1.08, 1.08, 1.02,  0.01,  0.03, 1140, 0.62, 1.05, "b"),
 ("FFFFFF", 1.00, 1.10, 0.95,  0.00,  0.00, 1100, 0.54, 1.07, "t"),
 ("FF9F1C", 1.20, 1.05, 0.99,  0.05, -0.04, 1124, 0.70, 1.04, "b"),
 ("00D1D1", 1.15, 1.07, 1.01, -0.03,  0.03, 1112, 0.48, 1.06, "t"),
 ("FFD60A", 1.25, 1.04, 0.97,  0.02, -0.02, 1136, 0.60, 1.03, "b"),
 ("9EF01A", 1.05, 1.09, 0.98, -0.01,  0.01, 1106, 0.52, 1.05, "t"),
 ("FF6FD8", 1.14, 1.06, 1.00,  0.03,  0.02, 1120, 0.64, 1.07, "b"),
][k]
print(*S)
PY
)
D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$IN")
TS=$(python3 -c "print(round($D*$TP,2))"); ND=$(python3 -c "print(round($D/$TEMPO,3))")
Y=$([ "$BAR" = t ] && echo 0 || echo "H-14")
TMP=$(mktemp -d)
ffmpeg -nostdin -v error -y -ss $TS -i "$IN" -frames:v 1 $TMP/tz.png
FX="eq=contrast=$CON:saturation=$SAT:gamma=$GAM,colorbalance=rs=$RS:bs=$BS,scale=$ZW:-2,crop=1080:1920,vignette=PI/5"
ffmpeg -nostdin -v error -y -loop 1 -t 0.7 -i $TMP/tz.png -i "$IN" -f lavfi -t 0.7 -i "anoisesrc=d=0.7:c=pink:a=0.5" -f lavfi -i "color=c=0x$COL:s=1080x14:r=30" -filter_complex "
[0:v]scale=1080:1920,setsar=1,$FX,zoompan=z='1.18-0.18*on/21':d=1:x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':s=1080x1920:fps=30,fade=t=out:st=0.6:d=0.1:color=white,format=yuv420p[t];
[1:v]setpts=PTS/$TEMPO,fps=30,setsar=1,$FX,fade=t=in:st=0:d=0.12:color=white[mb];
[mb][3:v]overlay=x='-W+W*t/$ND':y=$Y:shortest=1,format=yuv420p[m];
[t][m]concat=n=2:v=1:a=0,drawbox=x=0:y=0:w=iw:h=ih:color=0x$COL@0.9:t=10[v];
[2:a]highpass=f=600,lowpass=f=5000,afade=t=in:d=0.25,afade=t=out:st=0.35:d=0.35,volume=0.35,aresample=44100,aformat=channel_layouts=stereo[w];
[1:a]atempo=$TEMPO,equalizer=f=120:t=q:w=1:g=2.5,equalizer=f=3500:t=q:w=1:g=1.5,aresample=44100,aformat=channel_layouts=stereo[ma];
[w][ma]concat=n=2:v=0:a=1[a]" -map "[v]" -map "[a]" -c:v libx264 -preset veryfast -crf 25 -c:a aac -b:a 128k -movflags +faststart "$OUT"
rm -rf $TMP
