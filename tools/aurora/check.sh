set -eu
./azahar.AppImage "$PWD/out/Aurora.3dsx" >emulator.log 2>&1 &
pid=$!
trap 'kill "$pid" || true' EXIT
sleep 10
snap(){
 sleep 1
 import -window root "shots/$1.png"
}
key(){
 xdotool keydown "$1"
 sleep .2
 xdotool keyup "$1"
 sleep .3
}
snap menu
key a
snap orbit
key s
key Right
snap select
key a
snap wall
for file in shots/*.png; do
  echo "$file"
  convert "$file" -fuzz 4% -fill black +opaque '#75f3dd' -fill white -opaque '#75f3dd' -colorspace gray -format '%[fx:mean*w*h]' info: | awk '{print $1; if ($1<100) exit 1}'
done
