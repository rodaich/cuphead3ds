# Cuphead native renderer smoke test

This is a separate minimal 3DS executable. It deliberately does not link or start the TMNT game/menu systems. It loads up to five Cuphead idle-frame .t3x files from sdmc:/3ds/Cuphead3DS/, draws them with Citro2D on the top screen, and cycles through available frames.

Build from the repository root on a devkitPro Windows/MSYS2 or Linux environment:

    make -C cuphead_preview

The result is cuphead_preview.3dsx inside cuphead_preview. The main asset pipeline can run this build automatically when make and the devkitPro environment are available.

Copy the generated cuphead_preview.3dsx and the five matching .t3x files into the paths documented in build/cuphead3ds/sdcard/README.txt. Press START to exit.

This is a renderer test only. It does not implement player movement, collisions, enemies, stages, audio or gameplay.
