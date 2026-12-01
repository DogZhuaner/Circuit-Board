using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.ServiceProcess;
using System.Threading;
using System.Windows.Forms;

internal sealed class GatewayService : ServiceBase
{
    internal const string Id = "CircuitBoardGateway";
    internal static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    private Process worker;
    private volatile bool stopping;

    internal GatewayService() { ServiceName = Id; CanShutdown = true; }
    protected override void OnStart(string[] args)
    {
        var start = new ProcessStartInfo(Path.Combine(Root, @"runtime\python.exe"),
            "-I -B -u \"" + Path.Combine(Root, "service_worker.py") + "\"");
        start.WorkingDirectory = Root;
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        worker = new Process { StartInfo = start, EnableRaisingEvents = true };
        worker.Exited += delegate { if (!stopping) Environment.Exit(1); };
        worker.Start();
    }
    protected override void OnStop()
    {
        stopping = true;
        if (worker == null) return;
        try { if (!worker.HasExited) { worker.Kill(); worker.WaitForExit(10000); } }
        catch (InvalidOperationException) { }
        finally { worker.Dispose(); }
    }
    protected override void OnShutdown() { OnStop(); }

    [STAThread]
    private static void Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--service") {
            ServiceBase.Run(new GatewayService()); return;
        }
        Application.EnableVisualStyles();
        if (args.Length == 1 && (args[0] == "--start" || args[0] == "--stop")) {
            try { using (var sc = new ServiceController(Id)) {
                if (args[0] == "--start" && sc.Status == ServiceControllerStatus.Stopped) sc.Start();
                if (args[0] == "--stop" && sc.Status == ServiceControllerStatus.Running) sc.Stop();
            }} catch (Exception e) { MessageBox.Show(e.GetBaseException().Message, "本地网关"); }
            return;
        }
        try {
            Process.Start(new ProcessStartInfo(Path.Combine(Root, @"runtime\pythonw.exe"),
                "-I -B \"" + Path.Combine(Root, "gateway_console.py") + "\"") {
                WorkingDirectory = Root, UseShellExecute = false
            });
        } catch (Exception e) { MessageBox.Show(e.Message, "接线检测本地网关"); }
    }
}
