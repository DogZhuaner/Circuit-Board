@echo off
setlocal
cd /d "%~dp0"
where conda || exit /b 10
where nvcc || exit /b 7
where ollama || exit /b 8
call conda activate test
if errorlevel 1 exit /b 1
nvcc --version | findstr /c:"release 11.8" || exit /b 7
where python || exit /b 11
where yolo || exit /b 12
where labelImg || exit /b 13
set PYTHONUTF8=1
set YOLO_OFFLINE=true
set YOLO_AUTOINSTALL=false
set NO_ALBUMENTATIONS_UPDATE=1
set MPLBACKEND=Agg
set "YOLO_CONFIG_DIR=%cd%"
set "MPLCONFIGDIR=%cd%\matplotlib"
set "PYTHONDONTWRITEBYTECODE=1"
python -B "%~dp0..\verify.py" "%USERPROFILE%\PycharmProjects\test\augment.py"
if errorlevel 1 exit /b 9
python -c "import sys,os,tkinter,PySide6; assert os.path.samefile(sys.prefix,os.path.join(os.environ['USERPROFILE'],'Miniconda3','envs','test'))"
if errorlevel 1 exit /b 14
python -m pip check
if errorlevel 1 exit /b 2
python -c "import torch,torchvision,sys,ultralytics;print(sys.executable,ultralytics.__version__,torch.__version__,torchvision.__version__,torch.cuda.is_available(),torch.cuda.get_device_name(0));print(torch.ones(1,device='cuda')+1)"
if errorlevel 1 exit /b 3
call yolo version
if errorlevel 1 exit /b 4
call yolo detect train model=yolo11n.yaml data=data.yaml epochs=1 imgsz=128 batch=2 workers=0 device=0 pretrained=False amp=False plots=False project=runs name=verify exist_ok=True
if errorlevel 1 exit /b 5
if not exist "%cd%\runs\verify\weights\best.pt" exit /b 6
echo TRAIN_PASSED
