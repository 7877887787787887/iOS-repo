# Android 16 VM navigation on J72t, trial 712 B

[Watch the 15-second recording](J72t-Android16-712B-navigation-60fps.mp4) or [view the six key frames](J72t-Android16-712B-navigation-60fps.jpg).

This is a real-time ARM64 KVM demonstration on a Raspberry Pi 5 with two guest CPUs and 2 GiB of guest memory. It shows synthetic taps, scrolling, Settings, Files and Clock. It does not measure a physical iPad. The 60 fps export keeps the original timing. Icon measures the first visible local response. Screen measures the first matching layout.

[Decoded movement data](J72t-Android16-712B-navigation-60fps-verification.json) covers six mid-gesture windows. One of 94 intervals repeated a position. Brief gaps and app opening delays are still visible.

The source and measurements are on [the Android development branch](https://github.com/7877887787787887/iOS-repo/tree/codex/j72t-android16/ipad5-android16).

Video SHA-256 is `44d18400ec9d83405d5967309a195591208be8dac7fd1ca6de30e99f3bdeba55`.
