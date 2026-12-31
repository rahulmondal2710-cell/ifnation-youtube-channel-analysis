set -e
cd "$(dirname "$0")"; mkdir -p out/full
while [ $(ls out/full/s??.mp4 | wc -l) -lt 48 ]; do pgrep -f 'render.py work' >/dev/null || { [ $(ls out/full/s??.mp4 | wc -l) -eq 48 ] || { echo RENDER STOPPED; cat out/w*.log; exit 1; }; }; sleep 10; done
{ for i in 0 1 2 3; do echo "file '../c$i.mp4'"; done; for f in $(ls out/full/s??.mp4); do echo "file '$(basename $f)'"; done; } > out/full/l.txt
ffmpeg -loglevel error -y -t 88 -i out/mix.wav -i out/rest.wav -filter_complex "[0]aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur=88,atrim=0:88[a];[1]aformat=channel_layouts=stereo[b];[a][b]concat=n=2:v=0:a=1" out/all.wav
ffmpeg -loglevel error -y -f concat -safe 0 -i out/full/l.txt -i out/all.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -movflags +faststart out/video1_full_1080p.mp4
ffprobe -v error -show_entries stream=codec_name,width,height,nb_frames,duration:format=size,duration -of compact out/video1_full_1080p.mp4
ffmpeg -hide_banner -i out/video1_full_1080p.mp4 -vf blackdetect=d=0.8 -af ebur128=peak=true -f null - 2>&1 | grep -E "black_start|I:  |Peak:|rror|LRA:" | tail
ffmpeg -loglevel error -y -i out/video1_full_1080p.mp4 -vf scale=1280:720 -c:v libx264 -preset veryfast -crf 25 -c:a aac -b:a 128k -movflags +faststart out/video1_full_720p.mp4
ls -la out/video1_full*; echo DONE
