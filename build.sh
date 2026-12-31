cd "$(dirname "$0")"; mkdir -p out/full
ffmpeg -loglevel error -y -i audio/p1.mp3 -i audio/p2.mp3 -i audio/p3.mp3 -i audio/p4.mp3 -i audio/p5.mp3 -i audio/music.mp3 -i audio/crash.mp3 -i audio/magic.mp3 -i audio/bulb.mp3 -filter_complex "
[1]adelay=52000:all=1[b];[2]adelay=56000:all=1[c];[3]adelay=72900:all=1[d];[4]adelay=76900:all=1[e];
[0][b][c][d][e]amix=5:normalize=0:duration=longest,aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-15:TP=-2,aresample=48000,apad=whole_dur=88,asplit[v1][v2];
[5]aresample=48000,volume=-9dB,atrim=0:88,afade=t=out:st=86:d=2[m];[m][v2]sidechaincompress=threshold=0.04:ratio=5:attack=30:release=400[md];
[6]aresample=48000,volume=-9dB[s1];[7]aresample=48000,volume=-7dB,asplit[mg1][mg2];[mg1]adelay=13800:all=1[s2];[mg2]adelay=84300:all=1[s4];[8]aresample=48000,volume=-9dB,adelay=71300:all=1[s3];
[v1][md][s1][s2][s3][s4]amix=6:normalize=0:duration=first,alimiter=limit=0.89:level=0,atrim=0:88" -ar 48000 out/mix.wav &
P="$!"; for i in 0 1 2 3; do python3 pilot.py r $i & P="$P $!"; done; for p in $P; do wait $p; done
printf "file 'c0.mp4'\nfile 'c1.mp4'\nfile 'c2.mp4'\nfile 'c3.mp4'\n" > out/l.txt
ffmpeg -loglevel error -y -f concat -i out/l.txt -i out/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -movflags +faststart out/pilot.mp4
ffprobe -v error -show_entries stream=codec_name,width,height,nb_frames,duration:format=size -of compact out/pilot.mp4
ffmpeg -hide_banner -i out/pilot.mp4 -af ebur128=peak=true -vn -f null - 2>&1 | tail -12 | grep -E "I:|Peak:"
