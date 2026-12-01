# Benchmark

`droidclean bench --label before|after` measures, and `droidclean bench compare` prints the table.

| Metric | Source | Meaning |
|---|---|---|
| Available RAM | `MemAvailable` in `/proc/meminfo` | Memory apps can get without anything being killed |
| Processes / app processes | `ps -A`, app processes run as `u0_aNN` | How much is running in the background |
| Load (1 min) | `/proc/loadavg` | Average runnable threads; high means the CPU is busy |
| Swap used | `/proc/meminfo` | zram in use: lower means less compression work |
| Free storage | `df /data` | A phone with <10% free gets slow on every write |
| Cold start | `am start -W -S`, median of `--runs` | Time to the first frame of a fresh app process |
| Boot time | `--reboot`: `reboot` until `sys.boot_completed=1` | |

## Taking fair measurements

- Measure both times the same way: plugged in or not, Wi-Fi on, phone unlocked, on the home screen.
  `bench` wakes the screen and dismisses a swipe lock, but it can't get past a PIN.
- After a reboot, `bench` waits until the phone has been up for 3 minutes. Android compiles, syncs and
  restores state just after boot, and measuring then makes everything look worse.
- The first cold start after a reboot is slow for every app, because nothing is in the page cache yet.
  Use `--runs 5` if the numbers jump around.
- `compare` marks a change under 10% as "within noise". On an old phone, two runs a minute apart often
  differ by that much.
- Pass the same apps both times (`--apps a,b,c`) if you disabled one of the default ones.
