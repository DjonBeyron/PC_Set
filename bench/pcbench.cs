// pcbench.cs — честный нативный бенчмарк (C# 5, компилируется встроенным csc.exe из .NET Framework).
// Использование: pcbench.exe <cpu-st|cpu-mt|mem|disk|latency|game> [ключ=значение ...]
// Вывод: JSON-строки в stdout: {"ev":"tick",...} / {"ev":"result",...}
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

public static class Program
{
    static readonly CultureInfo IC = CultureInfo.InvariantCulture;
    static Dictionary<string, string> A = new Dictionary<string, string>();
    static object outLock = new object();

    static void Emit(string s) { lock (outLock) { Console.Out.WriteLine(s); Console.Out.Flush(); } }
    static string F(double d) { if (double.IsNaN(d) || double.IsInfinity(d)) return "0"; return d.ToString("0.###", IC); }
    static string Q(string s) { return "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\""; }
    static string Arr(List<double> l) { StringBuilder b = new StringBuilder("["); for (int i = 0; i < l.Count; i++) { if (i > 0) b.Append(','); b.Append(F(l[i])); } return b.Append(']').ToString(); }
    static double Arg(string k, double def) { string v; double d; if (A.TryGetValue(k, out v) && double.TryParse(v, NumberStyles.Float, IC, out d)) return d; return def; }
    static string ArgS(string k, string def) { string v; return A.TryGetValue(k, out v) ? v : def; }

    public static int Main(string[] args)
    {
        if (args.Length == 0) { Console.Error.WriteLine("usage: pcbench <test> [k=v]"); return 2; }
        for (int i = 1; i < args.Length; i++) { int p = args[i].IndexOf('='); if (p > 0) A[args[i].Substring(0, p)] = args[i].Substring(p + 1); }
        try
        {
            switch (args[0])
            {
                case "cpu-st": CpuSt(); break;
                case "cpu-mt": CpuMt(); break;
                case "mem": Mem(); break;
                case "disk": Disk(); break;
                case "latency": Latency(); break;
                case "game": Game(); break;
                case "info": Emit("{\"ev\":\"result\",\"test\":\"info\",\"cores\":" + Environment.ProcessorCount + ",\"x64\":" + (IntPtr.Size == 8 ? "true" : "false") + "}"); break;
                default: Console.Error.WriteLine("unknown test"); return 2;
            }
        }
        catch (Exception e) { Emit("{\"ev\":\"error\",\"test\":" + Q(args[0]) + ",\"msg\":" + Q(e.GetType().Name + ": " + e.Message) + "}"); return 1; }
        return 0;
    }

    // ───────────────────────── CPU ─────────────────────────
    // Каждое ядро-ядро возвращает «единиц работы» за вызов; единицы фиксированы => rate сопоставим между запусками.
    static byte[] compressData;
    static byte[] hashData;
    static void InitData()
    {
        if (compressData != null) return;
        Random r = new Random(12345);
        compressData = new byte[2 * 1024 * 1024];
        // полу-сжимаемые данные: слова из словаря
        string[] words = new string[256];
        for (int i = 0; i < words.Length; i++) { int n = 3 + r.Next(8); char[] c = new char[n]; for (int j = 0; j < n; j++) c[j] = (char)('a' + r.Next(26)); words[i] = new string(c) + " "; }
        int pos = 0;
        while (pos < compressData.Length) { string w = words[(int)Math.Pow(r.NextDouble(), 2) * 0 + r.Next(256) % (1 + r.Next(256))]; for (int k = 0; k < w.Length && pos < compressData.Length; k++) compressData[pos++] = (byte)w[k]; }
        hashData = new byte[1024 * 1024]; r.NextBytes(hashData);
    }

    static ulong KInt()  // ~ 4M итераций
    {
        ulong x = 88172645463325252UL, s = 0;
        for (int i = 0; i < 4000000; i++) { x ^= x << 13; x ^= x >> 7; x ^= x << 17; s += (x * 2685821657736338717UL) >> 33; if ((x & 7) == 0) s ^= x % 1000003; }
        return s;
    }
    static double KFloat()  // умножение матриц 80x80 double + sqrt/sin
    {
        const int N = 80; double[] a = new double[N * N], b = new double[N * N], c = new double[N * N];
        for (int i = 0; i < N * N; i++) { a[i] = (i % 17) * 0.13 + 1; b[i] = (i % 13) * 0.07 + 2; }
        for (int i = 0; i < N; i++) for (int k = 0; k < N; k++) { double v = a[i * N + k]; for (int j = 0; j < N; j++) c[i * N + j] += v * b[k * N + j]; }
        double s = 0; for (int i = 0; i < N * N; i++) s += Math.Sqrt(c[i]) + Math.Sin(c[i] * 1e-4);
        return s;
    }
    static int KHash() { using (SHA256 h = SHA256.Create()) { byte[] d = null; for (int i = 0; i < 4; i++) d = h.ComputeHash(hashData); return d[0]; } }
    static int KAes()
    {
        using (Aes aes = Aes.Create()) { aes.Key = new byte[32]; aes.IV = new byte[16]; aes.Mode = CipherMode.CBC; aes.Padding = PaddingMode.None;
            using (ICryptoTransform t = aes.CreateEncryptor()) { byte[] o = new byte[hashData.Length]; for (int i = 0; i < 2; i++) t.TransformBlock(hashData, 0, hashData.Length, o, 0); return o[0]; } }
    }
    static int KGzip() { using (MemoryStream ms = new MemoryStream()) { using (GZipStream g = new GZipStream(ms, CompressionMode.Compress, true)) g.Write(compressData, 0, compressData.Length); return (int)ms.Length; } }

    delegate void Kernel();
    static double Rate(Kernel k, double seconds)
    {
        k(); // прогрев
        Stopwatch sw = Stopwatch.StartNew(); long n = 0;
        while (sw.Elapsed.TotalSeconds < seconds) { k(); n++; }
        return n / sw.Elapsed.TotalSeconds;
    }

    static void CpuSt()
    {
        InitData();
        double sec = Arg("sec", 3);
        try { Thread.CurrentThread.Priority = ThreadPriority.Highest; } catch { }
        string[] names = { "int", "float", "sha256", "aes", "gzip" };
        Kernel[] ks = { delegate { KInt(); }, delegate { KFloat(); }, delegate { KHash(); }, delegate { KAes(); }, delegate { KGzip(); } };
        // масштаб, чтобы «очки» были порядка 100–1000 на типичном железе
        double[] scale = { 4.0, 2.5, 6.0, 3.0, 1.0 };
        StringBuilder sb = new StringBuilder(); double logSum = 0;
        for (int i = 0; i < ks.Length; i++)
        {
            double r = Rate(ks[i], sec); double pts = r * scale[i] * 10;
            Emit("{\"ev\":\"tick\",\"test\":\"cpu-st\",\"kernel\":" + Q(names[i]) + ",\"rate\":" + F(r) + "}");
            if (i > 0) sb.Append(','); sb.Append(Q(names[i])).Append(':').Append(F(pts)); logSum += Math.Log(pts);
        }
        Emit("{\"ev\":\"result\",\"test\":\"cpu-st\",\"score\":" + F(Math.Exp(logSum / ks.Length)) + ",\"kernels\":{" + sb + "}}");
    }

    static void CpuMt()
    {
        InitData();
        double dur = Arg("sec", 20); int th = (int)Arg("threads", Environment.ProcessorCount);
        long[] counts = new long[th]; volatile_stop = false;
        Thread[] ts = new Thread[th];
        for (int t = 0; t < th; t++)
        {
            int id = t;
            ts[t] = new Thread(delegate () { int i = 0; while (!volatile_stop) { switch (i++ % 4) { case 0: KInt(); break; case 1: KFloat(); break; case 2: KHash(); break; default: KGzip(); break; } counts[id]++; } });
            ts[t].Priority = ThreadPriority.Highest; ts[t].IsBackground = true; ts[t].Start();
        }
        List<double> tl = new List<double>(); long prev = 0; Stopwatch sw = Stopwatch.StartNew(); int sec = 0;
        while (sw.Elapsed.TotalSeconds < dur)
        {
            Thread.Sleep((int)Math.Max(1, 1000 * (sec + 1) - sw.ElapsedMilliseconds)); sec++;
            long tot = 0; for (int i = 0; i < th; i++) tot += Interlocked.Read(ref counts[i]);
            double rate = (tot - prev); prev = tot; tl.Add(rate);
            Emit("{\"ev\":\"tick\",\"test\":\"cpu-mt\",\"t\":" + sec + ",\"rate\":" + F(rate) + "}");
        }
        volatile_stop = true; for (int t = 0; t < th; t++) ts[t].Join();
        double avg = 0; for (int i = 0; i < tl.Count; i++) avg += tl[i]; avg /= Math.Max(1, tl.Count);
        int h = Math.Max(1, Math.Min(3, tl.Count)); double head = 0, tail = 0;
        for (int i = 0; i < h; i++) { head += tl[i]; tail += tl[tl.Count - 1 - i]; } head /= h; tail /= h;
        Emit("{\"ev\":\"result\",\"test\":\"cpu-mt\",\"score\":" + F(avg * 100) + ",\"threads\":" + th + ",\"headRate\":" + F(head * 100) + ",\"tailRate\":" + F(tail * 100) +
             ",\"dropPct\":" + F(head > 0 ? 100.0 * (head - tail) / head : 0) + ",\"timeline\":" + Arr(tl) + "}");
    }
    static volatile bool volatile_stop;

    // ───────────────────────── Память ─────────────────────────
    static void Mem()
    {
        int th = (int)Math.Min(Arg("threads", 4), Environment.ProcessorCount);
        int mbPer = (int)Arg("mb", 256); int n = mbPer * 1024 * 1024 / 8;
        long[][] bufs = new long[th][]; long[][] dst = new long[th][];
        for (int t = 0; t < th; t++) { bufs[t] = new long[n]; dst[t] = new long[n]; for (int i = 0; i < n; i += 512) bufs[t][i] = i; }
        double rd = MemRun(th, delegate (int id) { long[] b = bufs[id]; long s = 0; for (int i = 0; i < b.Length; i++) s += b[i]; return s; }, (double)mbPer);
        double wr = MemRun(th, delegate (int id) { long[] b = bufs[id]; for (int i = 0; i < b.Length; i++) b[i] = i; return 0; }, (double)mbPer);
        double cp = MemRun(th, delegate (int id) { Array.Copy(bufs[id], dst[id], bufs[id].Length); return 0; }, mbPer * 2.0);
        // задержка: случайный цикл по 64 МБ (Саттоло)
        int m = 16 * 1024 * 1024; int[] next = new int[m]; Random r = new Random(7);
        for (int i = 0; i < m; i++) next[i] = i;
        for (int i = m - 1; i > 0; i--) { int j = r.Next(i); int tmp = next[i]; next[i] = next[j]; next[j] = tmp; }
        int p = 0; int steps = 20000000; Stopwatch sw = Stopwatch.StartNew();
        for (int i = 0; i < steps; i++) p = next[p];
        double ns = sw.Elapsed.TotalMilliseconds * 1e6 / steps; if (p == -1) Emit("");
        Emit("{\"ev\":\"result\",\"test\":\"mem\",\"readMBs\":" + F(rd) + ",\"writeMBs\":" + F(wr) + ",\"copyMBs\":" + F(cp) + ",\"latencyNs\":" + F(ns) + ",\"threads\":" + th + "}");
    }
    delegate long MemFn(int id);
    static double MemRun(int th, MemFn fn, double mbPerThread)
    {
        double best = 0;
        for (int rep = 0; rep < 4; rep++)
        {
            Thread[] ts = new Thread[th]; Barrier_ready = 0; Stopwatch sw = new Stopwatch();
            for (int t = 0; t < th; t++) { int id = t; ts[t] = new Thread(delegate () { fn(id); }); }
            sw.Start(); for (int t = 0; t < th; t++) ts[t].Start(); for (int t = 0; t < th; t++) ts[t].Join(); sw.Stop();
            if (rep == 0) continue; // прогрев
            double v = mbPerThread * th / sw.Elapsed.TotalSeconds; if (v > best) best = v;
        }
        return best;
    }
    static int Barrier_ready;

    // ───────────────────────── Диск ─────────────────────────
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern IntPtr CreateFile(string name, uint access, uint share, IntPtr sec, uint disp, uint flags, IntPtr tmpl);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool ReadFile(IntPtr h, IntPtr buf, uint n, out uint read, IntPtr ov);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool WriteFile(IntPtr h, IntPtr buf, uint n, out uint written, IntPtr ov);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool SetFilePointerEx(IntPtr h, long dist, out long newPos, uint method);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    static readonly IntPtr INVALID = new IntPtr(-1);
    const uint GENERIC_READ = 0x80000000, GENERIC_WRITE = 0x40000000, CREATE_ALWAYS = 2, OPEN_EXISTING = 3;
    const uint F_NOBUF = 0x20000000, F_WT = 0x80000000, F_SEQ = 0x08000000;

    static IntPtr Open(string path, bool write, bool create)
    {
        uint fl = F_NOBUF | (write ? F_WT : 0);
        IntPtr h = CreateFile(path, write ? (GENERIC_READ | GENERIC_WRITE) : GENERIC_READ, 3, IntPtr.Zero, create ? CREATE_ALWAYS : OPEN_EXISTING, fl, IntPtr.Zero);
        if (h == INVALID) throw new IOException("CreateFile failed: " + Marshal.GetLastWin32Error());
        return h;
    }
    static IntPtr Aligned(int size, out IntPtr raw) { raw = Marshal.AllocHGlobal(size + 4096); long a = (raw.ToInt64() + 4095) & ~4095L; return new IntPtr(a); }

    static void Disk()
    {
        if (Environment.OSVersion.Platform != PlatformID.Win32NT) { Emit("{\"ev\":\"error\",\"test\":\"disk\",\"msg\":\"только Windows\"}"); return; }
        string dir = ArgS("dir", Path.GetTempPath()); long sizeMB = (long)Arg("mb", 2048); int randSec = (int)Arg("randsec", 5);
        Directory.CreateDirectory(dir);
        string file = Path.Combine(dir, "pcset_bench_" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".tmp");
        const int BLK = 1024 * 1024; long total = sizeMB * 1024 * 1024; IntPtr raw; IntPtr buf = Aligned(BLK, out raw);
        byte[] fill = new byte[BLK]; new Random(99).NextBytes(fill); Marshal.Copy(fill, 0, buf, BLK); // несжимаемые данные
        List<double> wTl = new List<double>(), rTl = new List<double>();
        double seqW = 0, seqR = 0, r4q1 = 0, r4q16 = 0, w4q1 = 0, r4lat = 0, seqR8 = 0, seqW8 = 0;
        try
        {
            IntPtr h = Open(file, true, true); uint done; long written = 0; Stopwatch sw = Stopwatch.StartNew(); long secBytes = 0; int sec = 0;
            while (written < total)
            {
                if (!WriteFile(h, buf, BLK, out done, IntPtr.Zero)) throw new IOException("WriteFile: " + Marshal.GetLastWin32Error());
                written += done; secBytes += done;
                if (sw.Elapsed.TotalSeconds >= sec + 1) { sec++; double mb = secBytes / 1048576.0; secBytes = 0; wTl.Add(mb); Emit("{\"ev\":\"tick\",\"test\":\"disk\",\"phase\":\"seq-write\",\"t\":" + sec + ",\"mbs\":" + F(mb) + "}"); }
            }
            seqW = (written / 1048576.0) / sw.Elapsed.TotalSeconds; CloseHandle(h);

            h = Open(file, false, false); long read = 0; sw = Stopwatch.StartNew(); secBytes = 0; sec = 0;
            while (read < total)
            {
                if (!ReadFile(h, buf, BLK, out done, IntPtr.Zero) || done == 0) break;
                read += done; secBytes += done;
                if (sw.Elapsed.TotalSeconds >= sec + 1) { sec++; double mb = secBytes / 1048576.0; secBytes = 0; rTl.Add(mb); Emit("{\"ev\":\"tick\",\"test\":\"disk\",\"phase\":\"seq-read\",\"t\":" + sec + ",\"mbs\":" + F(mb) + "}"); }
            }
            seqR = (read / 1048576.0) / sw.Elapsed.TotalSeconds; CloseHandle(h);

            seqR8 = SeqMulti(file, total, 8, false); Emit("{\"ev\":\"tick\",\"test\":\"disk\",\"phase\":\"seq-read-q8\",\"mbs\":" + F(seqR8) + "}");
            seqW8 = SeqMulti(file, total, 8, true); Emit("{\"ev\":\"tick\",\"test\":\"disk\",\"phase\":\"seq-write-q8\",\"mbs\":" + F(seqW8) + "}");
            double lat; r4q1 = RandIo(file, total, 1, randSec, false, out lat); r4lat = lat;
            Emit("{\"ev\":\"tick\",\"test\":\"disk\",\"phase\":\"rand-read-q1\",\"iops\":" + F(r4q1) + "}");
            r4q16 = RandIo(file, total, 16, randSec, false, out lat);
            Emit("{\"ev\":\"tick\",\"test\":\"disk\",\"phase\":\"rand-read-q16\",\"iops\":" + F(r4q16) + "}");
            w4q1 = RandIo(file, total, 1, randSec, true, out lat);
        }
        finally { try { File.Delete(file); } catch { } Marshal.FreeHGlobal(raw); }
        double minW = 0; if (wTl.Count > 3) { minW = double.MaxValue; for (int i = 1; i < wTl.Count; i++) if (wTl[i] < minW) minW = wTl[i]; }
        Emit("{\"ev\":\"result\",\"test\":\"disk\",\"dir\":" + Q(dir) + ",\"sizeMB\":" + sizeMB + ",\"seqWriteMBs\":" + F(seqW) + ",\"seqReadMBs\":" + F(seqR) +
             ",\"rand4kReadQ1Iops\":" + F(r4q1) + ",\"rand4kReadQ1LatUs\":" + F(r4lat) + ",\"rand4kReadQ16Iops\":" + F(r4q16) + ",\"rand4kWriteQ1Iops\":" + F(w4q1) +
             ",\"seqReadQ8MBs\":" + F(seqR8) + ",\"seqWriteQ8MBs\":" + F(seqW8) + ",\"seqWriteMinMBs\":" + F(minW) + ",\"writeTimeline\":" + Arr(wTl) + ",\"readTimeline\":" + Arr(rTl) + "}");
    }

    // Последовательные операции 1 МБ в N потоков (глубина очереди N) — сопоставимо с цифрами производителей SSD
    static double SeqMulti(string file, long total, int threads, bool write)
    {
        const int BLK = 1024 * 1024; long perThread = (total / threads) / BLK * BLK; long done = 0; Thread[] ts = new Thread[threads];
        for (int t = 0; t < threads; t++)
        {
            int id = t;
            ts[t] = new Thread(delegate ()
            {
                IntPtr rw; IntPtr b = Aligned(BLK, out rw); byte[] d = new byte[BLK]; new Random(id + 5).NextBytes(d); Marshal.Copy(d, 0, b, BLK);
                IntPtr h = Open(file, write, false); long np; uint n; long off = id * perThread, end = off + perThread, mine = 0;
                SetFilePointerEx(h, off, out np, 0);
                while (off < end) { if (write) WriteFile(h, b, BLK, out n, IntPtr.Zero); else ReadFile(h, b, BLK, out n, IntPtr.Zero); if (n == 0) break; off += n; mine += n; }
                Interlocked.Add(ref done, mine); CloseHandle(h); Marshal.FreeHGlobal(rw);
            });
            ts[t].IsBackground = true;
        }
        Stopwatch sw = Stopwatch.StartNew(); for (int t = 0; t < threads; t++) ts[t].Start(); for (int t = 0; t < threads; t++) ts[t].Join(); sw.Stop();
        return (done / 1048576.0) / sw.Elapsed.TotalSeconds;
    }

    static double RandIo(string file, long total, int threads, int seconds, bool write, out double latUs)
    {
        long blocks = total / 4096; long ops = 0; long ticks = 0; bool stop = false; Thread[] ts = new Thread[threads];
        for (int t = 0; t < threads; t++)
        {
            int id = t;
            ts[t] = new Thread(delegate ()
            {
                IntPtr rw; IntPtr b = Aligned(4096, out rw); IntPtr h = Open(file, write, false); Random r = new Random(1000 + id); uint n; long np;
                byte[] d = new byte[4096]; r.NextBytes(d); Marshal.Copy(d, 0, b, 4096);
                long myOps = 0, myTicks = 0;
                while (!stop)
                {
                    long off = ((long)(r.NextDouble() * blocks)) * 4096; long t0 = Stopwatch.GetTimestamp();
                    SetFilePointerEx(h, off, out np, 0);
                    if (write) WriteFile(h, b, 4096, out n, IntPtr.Zero); else ReadFile(h, b, 4096, out n, IntPtr.Zero);
                    myTicks += Stopwatch.GetTimestamp() - t0; myOps++;
                }
                Interlocked.Add(ref ops, myOps); Interlocked.Add(ref ticks, myTicks); CloseHandle(h); Marshal.FreeHGlobal(rw);
            });
            ts[t].IsBackground = true; ts[t].Start();
        }
        Stopwatch sw = Stopwatch.StartNew(); Thread.Sleep(seconds * 1000); stop = true; for (int t = 0; t < threads; t++) ts[t].Join(); sw.Stop();
        latUs = ops > 0 ? (ticks * 1e6 / Stopwatch.Frequency) / ops : 0;
        return ops / sw.Elapsed.TotalSeconds;
    }

    // ───────────────────────── Задержки (лаги/DPC) ─────────────────────────
    [DllImport("winmm.dll")] static extern uint timeBeginPeriod(uint ms);
    [DllImport("winmm.dll")] static extern uint timeEndPeriod(uint ms);

    static void Latency()
    {
        double sec = Arg("sec", 10);
        try { Thread.CurrentThread.Priority = ThreadPriority.Highest; } catch { }
        double freq = Stopwatch.Frequency; long start = Stopwatch.GetTimestamp(); long last = start; long end = start + (long)(sec * freq);
        long gt100 = 0, gt500 = 0, gt1ms = 0, gt5ms = 0, gt10ms = 0; double maxGap = 0; long iters = 0; double sumGap = 0;
        while (true)
        {
            long now = Stopwatch.GetTimestamp(); double gap = (now - last) * 1e6 / freq; last = now; iters++;
            if (gap > 100) { gt100++; if (gap > 500) { gt500++; if (gap > 1000) { gt1ms++; if (gap > 5000) { gt5ms++; if (gap > 10000) gt10ms++; } } } }
            if (gap > maxGap) maxGap = gap; if (gap > 100) sumGap += gap;
            if (now >= end) break;
        }
        // джиттер Sleep(1)
        List<double> sl = new List<double>(); for (int i = 0; i < 200; i++) { long a = Stopwatch.GetTimestamp(); Thread.Sleep(1); sl.Add((Stopwatch.GetTimestamp() - a) * 1000.0 / freq); }
        sl.Sort(); double med = sl[sl.Count / 2], p99 = sl[(int)(sl.Count * 0.99)];
        double hiMed = 0;
        try
        {   // с таймером 1 мс (так делают игры и мультимедиа-программы)
            timeBeginPeriod(1); List<double> s2 = new List<double>();
            for (int i = 0; i < 200; i++) { long a = Stopwatch.GetTimestamp(); Thread.Sleep(1); s2.Add((Stopwatch.GetTimestamp() - a) * 1000.0 / freq); }
            timeEndPeriod(1); s2.Sort(); hiMed = s2[s2.Count / 2];
        } catch (Exception) { }
        Emit("{\"ev\":\"result\",\"test\":\"latency\",\"sec\":" + F(sec) + ",\"maxGapUs\":" + F(maxGap) + ",\"gapsOver100us\":" + gt100 + ",\"gapsOver500us\":" + gt500 + ",\"gapsOver1ms\":" + gt1ms +
             ",\"gapsOver5ms\":" + gt5ms + ",\"gapsOver10ms\":" + gt10ms + ",\"stallPctTime\":" + F(100.0 * sumGap / (sec * 1e6)) + ",\"sleep1MedianMs\":" + F(med) + ",\"sleep1P99Ms\":" + F(p99) + ",\"sleep1HiResMedianMs\":" + F(hiMed) + "}");
    }

    // ───────────────────────── Игровая симуляция (CPU-часть кадра) ─────────────────────────
    sealed class World
    {
        public int N; public float[] x, y, vx, vy; public int[] grid; public int gw = 64;
        public World(int n) { N = n; x = new float[n]; y = new float[n]; vx = new float[n]; vy = new float[n]; Random r = new Random(5); for (int i = 0; i < n; i++) { x[i] = (float)r.NextDouble() * 1000; y[i] = (float)r.NextDouble() * 1000; vx[i] = (float)r.NextDouble() - 0.5f; vy[i] = (float)r.NextDouble() - 0.5f; } }
    }
    static void Game()
    {
        double sec = Arg("sec", 15); int th = Environment.ProcessorCount; World w = new World(6000);
        List<double> ft = new List<double>(); Stopwatch total = Stopwatch.StartNew(); Stopwatch fr = new Stopwatch(); double lastT = 0;
        int workers = Math.Max(1, th - 1); ManualResetEvent[] go = new ManualResetEvent[workers], fin = new ManualResetEvent[workers]; bool quit = false;
        float dt = 0.016f;
        Thread[] ts = new Thread[workers];
        for (int k = 0; k < workers; k++)
        {
            int id = k; go[k] = new ManualResetEvent(false); fin[k] = new ManualResetEvent(false);
            ts[k] = new Thread(delegate () { while (true) { go[id].WaitOne(); go[id].Reset(); if (quit) return; GameJob(w, id, workers, dt); fin[id].Set(); } }); ts[k].IsBackground = true; ts[k].Start();
        }
        while (total.Elapsed.TotalSeconds < sec)
        {
            fr.Restart();
            for (int k = 0; k < workers; k++) { fin[k].Reset(); go[k].Set(); }
            // «главный поток»: логика + подготовка draw-calls
            double acc = 0; for (int i = 0; i < 20000; i++) acc += Math.Sin(i * 0.001) * Math.Cos(i * 0.002);
            for (int k = 0; k < workers; k++) fin[k].WaitOne();
            if (acc == 12345.6789) Emit("");
            double ms = fr.Elapsed.TotalMilliseconds; ft.Add(ms);
            if (total.Elapsed.TotalSeconds - lastT >= 1) { lastT = total.Elapsed.TotalSeconds; Emit("{\"ev\":\"tick\",\"test\":\"game\",\"t\":" + F(lastT) + ",\"frameMs\":" + F(ms) + "}"); }
        }
        quit = true; for (int k = 0; k < workers; k++) go[k].Set();
        List<double> s = new List<double>(ft); s.Sort(); double sum = 0; for (int i = 0; i < ft.Count; i++) sum += ft[i];
        double avgMs = sum / ft.Count; double p99 = s[(int)(s.Count * 0.99)], p999 = s[(int)(s.Count * 0.999)];
        // «1% low fps» = средний fps худшего 1% кадров
        int worstN = Math.Max(1, s.Count / 100); double worstSum = 0; for (int i = s.Count - worstN; i < s.Count; i++) worstSum += s[i];
        int stutters = 0; for (int i = 0; i < ft.Count; i++) if (ft[i] > avgMs * 2.5) stutters++;
        Emit("{\"ev\":\"result\",\"test\":\"game\",\"frames\":" + ft.Count + ",\"avgFps\":" + F(1000.0 / avgMs) + ",\"low1Fps\":" + F(1000.0 / (worstSum / worstN)) + ",\"p99Ms\":" + F(p99) + ",\"p999Ms\":" + F(p999) + ",\"maxMs\":" + F(s[s.Count - 1]) + ",\"stutters\":" + stutters + ",\"threads\":" + th + "}");
    }
    static void GameJob(World w, int id, int workers, float dt)
    {
        int n = w.N, a = n * id / workers, b = n * (id + 1) / workers;
        for (int i = a; i < b; i++)
        {
            float fx = 0, fy = 0; // взаимодействие с «соседями» (псевдо-AI/физика)
            for (int k = 1; k <= 24; k++) { int j = (i + k * 97) % n; float dx = w.x[j] - w.x[i], dy = w.y[j] - w.y[i]; float d2 = dx * dx + dy * dy + 1f; float inv = 1f / (float)Math.Sqrt(d2); fx += dx * inv / d2; fy += dy * inv / d2; }
            w.vx[i] += fx * dt; w.vy[i] += fy * dt; w.x[i] += w.vx[i]; w.y[i] += w.vy[i];
            if (w.x[i] < 0 || w.x[i] > 1000) w.vx[i] = -w.vx[i]; if (w.y[i] < 0 || w.y[i] > 1000) w.vy[i] = -w.vy[i];
        }
    }
}
