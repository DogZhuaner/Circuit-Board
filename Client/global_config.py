import os
from pathlib import Path

class Global_Config:
    ProjectRoot = Path(os.environ.get("CIRCUIT_CLIENT_HOME") or Path(__file__).resolve().parent).resolve()
    #image
    selectSwitchArea = str(ProjectRoot/'image'/'fullscreen.jpg')
    live_capture_path = str(ProjectRoot/'image'/'live_capture.png')
    history_capture_dir = str(ProjectRoot/ 'image' / 'Hand_capture')
    #data
    rule_path = ProjectRoot/'data'/'rules'
    current_rule = ProjectRoot/'data'/'rules'/'current_rule.json'
    test_rule = current_rule if current_rule.exists() else ProjectRoot/'data'/'rules'/'长动.json'
    union_find_json_path = ProjectRoot/'data'/'union_find.json'
    rule_csv_path = ProjectRoot/'data'/'rule.csv'
    label_csv = str(ProjectRoot/'data'/'label.csv')
    new_result_json = ProjectRoot / 'data' / 'result' / 'new'/ "result.json"
    old_result_json = ProjectRoot / 'data' / 'result' / 'old'/ "result.json"
    # 兼容旧脚本中的 *_json_path 命名。
    new_result_json_path = new_result_json
    old_result_json_path = old_result_json
    #weights
    Hand_and_switch = ProjectRoot/'weights'/'hand_and_switch.pt'

    # rule server
    rule_server_ip = '127.0.0.1'  # 默认教师端IP
    rule_server_port = 8000       # 默认端口号

    switch_status = True
    error_wiring_count = 0

    # 全局分数管理
    flag=0        #判断标志
    total_score = 0   # 总分
    current_session_score = 0     # 当前会话得分
    wired_status = ""
    current_A = ""     #当前触点A
    current_B = ""     #当前触点B
    wiring_results = []           # 接线结果历史
    current_wiring_events = []     # 当前批次新增/撤销接线事件
    is_first_score = False
