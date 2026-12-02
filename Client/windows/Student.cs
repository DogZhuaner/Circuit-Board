using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class StudentWindow : Form
{
    private readonly WebView2 web = new WebView2();
    private readonly ToolStrip bar = new ToolStrip();
    private readonly ToolStripButton back, scale, full;
    private readonly Panel error = new Panel();
    private readonly Label message = new Label();
    private readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    private Uri entry;
    private bool fullscreen, closing, allowClose;
    private Rectangle normalBounds;
    private FormWindowState normalState;
    private ulong navigation;

    private readonly bool review;

    internal StudentWindow(bool startFullscreen, bool practiceReview)
    {
        review = practiceReview;
        Text = review ? "回顾练习 · 本地网关" : "接线实训 · 学生端";
        Font = new Font("Microsoft YaHei UI", 10);
        MinimumSize = new Size(640, 420);
        Size = new Size(1152, 780);
        StartPosition = FormStartPosition.CenterScreen;
        WindowState = FormWindowState.Maximized;
        bar.GripStyle = ToolStripGripStyle.Hidden;
        bar.Padding = new Padding(8, 5, 8, 5);
        bar.BackColor = Color.FromArgb(235, 244, 244);
        bar.Font = Font;
        back = Action("返回", delegate { if (web.CanGoBack) web.GoBack(); });
        back.Enabled = false;
        Action("刷新", delegate { if (error.Visible) Connect(); else web.Reload(); });
        bar.Items.Add(new ToolStripSeparator());
        Action("缩小", delegate { Zoom(-1); });
        scale = Action("100%", delegate { SetZoom(1); });
        scale.ToolTipText = "恢复原始大小（Ctrl+0）";
        Action("放大", delegate { Zoom(1); });
        full = Action("全屏  F11", delegate { Fullscreen(!fullscreen); });
        full.Alignment = ToolStripItemAlignment.Right;

        error.Dock = DockStyle.Fill;
        error.BackColor = Color.White;
        var box = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.TopDown,
            WrapContents = false, Padding = new Padding(28) };
        message.AutoSize = true;
        message.MaximumSize = new Size(580, 0);
        var retry = new Button { Text = "重新连接", AutoSize = true, Margin = new Padding(0, 16, 0, 0) };
        retry.Click += delegate { Connect(); };
        box.Controls.Add(message); box.Controls.Add(retry); error.Controls.Add(box);
        web.Dock = DockStyle.Fill;
        Controls.Add(web); Controls.Add(error); Controls.Add(bar);
        message.Text = "正在打开学生端…";
        Shown += async delegate {
            if (startFullscreen) Fullscreen(true);
            try {
                string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "CircuitBoardGateway", "StudentWebView");
                var env = await CoreWebView2Environment.CreateAsync(null, profile);
                await web.EnsureCoreWebView2Async(env);
                ConfigureWebView();
                Connect();
            } catch (WebView2RuntimeNotFoundException) {
                Failed("这台电脑需要安装 Microsoft Edge WebView2 Runtime。安装后请重新打开学生端。");
                retry.Enabled = false;
            } catch (Exception ex) { Failed("无法初始化学生窗口：" + ex.Message); retry.Enabled = false; }
        };
    }

    private ToolStripButton Action(string text, EventHandler handler)
    {
        var item = new ToolStripButton(text) { Padding = new Padding(5, 2, 5, 2) };
        item.Click += handler; bar.Items.Add(item); return item;
    }

    private void ConfigureWebView()
    {
        var core = web.CoreWebView2;
        core.Settings.AreHostObjectsAllowed = false;
        core.Settings.IsPasswordAutosaveEnabled = false;
        core.NewWindowRequested += delegate(object sender, CoreWebView2NewWindowRequestedEventArgs e) {
            e.Handled = true;
            Uri url;
            if (Uri.TryCreate(e.Uri, UriKind.Absolute, out url) &&
                (url.Scheme == "https" || url.Scheme == "http")) core.Navigate(url.AbsoluteUri);
        };
        core.NavigationStarting += delegate(object sender, CoreWebView2NavigationStartingEventArgs e) {
            navigation = e.NavigationId;
        };
        core.NavigationCompleted += delegate(object sender, CoreWebView2NavigationCompletedEventArgs e) {
            if (e.NavigationId != navigation) return;
            if (closing) {
                closing = false;
                if (e.IsSuccess && core.Source == "about:blank") { allowClose = true; BeginInvoke(new System.Action(Close)); return; }
            }
            if (!e.IsSuccess && e.WebErrorStatus != CoreWebView2WebErrorStatus.OperationCanceled)
                if (review) Failed("无法打开练习回顾，请检查本地网关服务是否已启动。");
                else Failed("无法加载学生页面。请检查网络及网关「通信设置」中的服务器地址。\n\n" + entry + "\n" + e.WebErrorStatus);
            else if (e.IsSuccess) { error.Visible = false; web.Visible = true; web.Focus(); }
        };
        core.HistoryChanged += delegate { back.Enabled = web.CanGoBack; };
        core.WindowCloseRequested += delegate { Close(); };
        core.ContainsFullScreenElementChanged += delegate { Fullscreen(core.ContainsFullScreenElement); };
        web.ZoomFactorChanged += delegate { scale.Text = Math.Round(web.ZoomFactor * 100) + "%"; };
        web.KeyDown += delegate(object sender, KeyEventArgs e) {
            if (Shortcut(e.KeyData)) { e.Handled = true; e.SuppressKeyPress = true; }
        };
    }

    private void Connect()
    {
        if (web.CoreWebView2 == null) return;
        try {
            if (review) {
                entry = new Uri("http://127.0.0.1:6001/practice-review/");
                error.Visible = false; web.Visible = true; web.CoreWebView2.Navigate(entry.AbsoluteUri); return;
            }
            string home = File.ReadAllText(Path.Combine(root, "client-home.txt")).Trim();
            var cfg = new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(
                File.ReadAllText(Path.Combine(home, "local_gateway_config.json")));
            Uri server;
            object value;
            if (!cfg.TryGetValue("server_base", out value) || !Uri.TryCreate(value as string, UriKind.Absolute, out server) ||
                (server.Scheme != "https" && server.Scheme != "http") || server.UserInfo.Length > 0)
                throw new InvalidDataException("请在网关通信设置中保存有效的服务器地址。");
            entry = new Uri(server.AbsoluteUri.TrimEnd('/') + "/entry");
            error.Visible = false; web.Visible = true;
            web.CoreWebView2.Navigate(entry.AbsoluteUri);
        } catch (Exception ex) { Failed(ex.Message); }
    }

    private void Failed(string reason)
    {
        message.Text = reason; web.Visible = false; error.Visible = true;
    }

    private void SetZoom(double value)
    {
        if (web.CoreWebView2 == null) return;
        web.ZoomFactor = Math.Max(0.5, Math.Min(2.5, value));
        scale.Text = Math.Round(web.ZoomFactor * 100) + "%";
    }
    private void Zoom(int step) { SetZoom((Math.Round(web.ZoomFactor * 10) + step) / 10); }

    private void Fullscreen(bool enable)
    {
        if (enable == fullscreen) return;
        fullscreen = enable;
        if (enable) {
            normalState = WindowState;
            normalBounds = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
            var monitor = Screen.FromControl(this).Bounds;
            WindowState = FormWindowState.Normal; FormBorderStyle = FormBorderStyle.None;
            Bounds = monitor; bar.Visible = false;
        } else {
            FormBorderStyle = FormBorderStyle.Sizable; Bounds = normalBounds;
            WindowState = normalState; bar.Visible = true;
        }
        web.Focus();
    }

    private bool Shortcut(Keys keys)
    {
        switch (keys) {
            case Keys.F11: Fullscreen(!fullscreen); return true;
            case Keys.Escape: if (fullscreen) { Fullscreen(false); return true; } return false;
            case Keys.Control | Keys.Add: case Keys.Control | Keys.Oemplus:
            case Keys.Control | Keys.Shift | Keys.Oemplus: Zoom(1); return true;
            case Keys.Control | Keys.Subtract: case Keys.Control | Keys.OemMinus: Zoom(-1); return true;
            case Keys.Control | Keys.D0: case Keys.Control | Keys.NumPad0: SetZoom(1); return true;
            default: return false;
        }
    }

    protected override bool ProcessCmdKey(ref Message msg, Keys keys)
    { return Shortcut(keys) || base.ProcessCmdKey(ref msg, keys); }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        base.OnFormClosing(e);
        if (e.Cancel || allowClose || e.CloseReason != CloseReason.UserClosing ||
            web.CoreWebView2 == null || error.Visible || web.CoreWebView2.Source == "about:blank") return;
        // A real navigation lets the exam page run beforeunload and pagehide.
        e.Cancel = true;
        // Chromium can cancel before navigation starts, so a later close must retry.
        closing = true;
        web.CoreWebView2.Navigate("about:blank");
    }

    [STAThread]
    private static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new StudentWindow(Array.IndexOf(args, "--fullscreen") >= 0, Array.IndexOf(args, "--practice-review") >= 0));
    }
}
