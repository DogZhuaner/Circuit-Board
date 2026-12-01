using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;

internal static class Setup
{
    [STAThread]
    static int Main(string[] args)
    {
        bool silent = args.Length == 1 && args[0] == "--quiet";
        string root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "CircuitBoardGateway");
        string staging = root + "-" + Guid.NewGuid().ToString("N");
        string log = Path.Combine(Path.GetTempPath(), "CircuitBoardGateway-setup.log");
        bool moved = false;
        try {
            if (Directory.Exists(root)) throw new IOException("该软件已安装。请先从 Windows 设置中卸载旧版。");
            string home = @"C:\Client";
            foreach (string file in new[] { "local_gateway_config.json", @"weights\hand_and_switch.pt" })
                if (!File.Exists(Path.Combine(home,file))) throw new FileNotFoundException("缺少客户端部署文件：" + Path.Combine(home,file));
            if (!silent && MessageBox.Show("安装接线检测本地网关，并设为开机自动启动？", "安装本地网关", MessageBoxButtons.OKCancel) != DialogResult.OK) return 1;
            Directory.CreateDirectory(staging);
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("package.zip"))
            using (var archive = new ZipArchive(stream, ZipArchiveMode.Read)) archive.ExtractToDirectory(staging);
            File.WriteAllText(Path.Combine(staging, "client-home.txt"),home);
            Directory.Move(staging,root); moved = true;
            var start = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                "-NoProfile -ExecutionPolicy RemoteSigned -NonInteractive -File \"" + Path.Combine(root,"Install-Service.ps1") + "\"");
            start.UseShellExecute=false; start.CreateNoWindow=true;
            start.RedirectStandardOutput=true; start.RedirectStandardError=true;
            using(var p=Process.Start(start)) {
                var stdout=p.StandardOutput.ReadToEndAsync(); var stderr=p.StandardError.ReadToEndAsync();
                p.WaitForExit(); File.WriteAllText(log, stdout.Result + stderr.Result);
                if(p.ExitCode!=0) throw new Exception("服务安装失败。日志：" + log);
            }
            if(!silent) MessageBox.Show("安装完成。可从桌面打开“接线检测本地网关”。","本地网关");
            return 0;
        } catch(Exception e) {
            File.AppendAllText(log,Environment.NewLine+e.ToString());
            if (Directory.Exists(staging)) Directory.Delete(staging,true);
            if (moved && Directory.Exists(root)) {
                // Only remove the new package if rollback has removed its service.
                using (var sc=new System.ServiceProcess.ServiceController("CircuitBoardGateway")) {
                    try { var state=sc.Status; } catch(InvalidOperationException) { Directory.Delete(root,true); }
                }
            }
            if(!silent) MessageBox.Show(e.Message,"安装失败"); return 1;
        }
    }
}
