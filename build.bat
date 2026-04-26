@echo off
chcp 65001 >nul
echo ============================================
echo   韩中术语校对工具 - 打包脚本
echo ============================================
echo.

echo [1/3] 检查 PyInstaller...
pip install pyinstaller -q
if errorlevel 1 (
    echo 错误: 安装 PyInstaller 失败
    pause
    exit /b 1
)

echo [2/3] 开始打包...
pyinstaller --noconfirm build.spec
if errorlevel 1 (
    echo 错误: 打包失败
    pause
    exit /b 1
)

echo [3/3] 复制配置文件模板...
if not exist "dist\PG Reviewer\cfg.local.json" (
    echo {                                                          > "dist\PG Reviewer\cfg.local.json"
    echo   "review_api": {                                         >> "dist\PG Reviewer\cfg.local.json"
    echo     "api_key": "",                                        >> "dist\PG Reviewer\cfg.local.json"
    echo     "api_key_env": "",                                    >> "dist\PG Reviewer\cfg.local.json"
    echo     "api_format": "openai",                               >> "dist\PG Reviewer\cfg.local.json"
    echo     "base_url": "",                                       >> "dist\PG Reviewer\cfg.local.json"
    echo     "model": ""                                           >> "dist\PG Reviewer\cfg.local.json"
    echo   },                                                      >> "dist\PG Reviewer\cfg.local.json"
    echo   "consistency_api": {                                    >> "dist\PG Reviewer\cfg.local.json"
    echo     "api_key": "",                                        >> "dist\PG Reviewer\cfg.local.json"
    echo     "api_key_env": "",                                    >> "dist\PG Reviewer\cfg.local.json"
    echo     "api_format": "openai",                               >> "dist\PG Reviewer\cfg.local.json"
    echo     "base_url": "",                                       >> "dist\PG Reviewer\cfg.local.json"
    echo     "model": ""                                           >> "dist\PG Reviewer\cfg.local.json"
    echo   },                                                      >> "dist\PG Reviewer\cfg.local.json"
    echo   "review_policy": "",                                    >> "dist\PG Reviewer\cfg.local.json"
    echo   "consistency_policy": "",                               >> "dist\PG Reviewer\cfg.local.json"
    echo   "MAX_WORKERS": 2,                                       >> "dist\PG Reviewer\cfg.local.json"
    echo   "BATCH_SIZE": 5,                                        >> "dist\PG Reviewer\cfg.local.json"
    echo   "default_directory": ""                                 >> "dist\PG Reviewer\cfg.local.json"
    echo }                                                         >> "dist\PG Reviewer\cfg.local.json"
)

echo.
echo ============================================
echo   打包完成!
echo   输出目录: dist\PG Reviewer\
echo   运行: dist\PG Reviewer\PG Reviewer.exe
echo ============================================
pause
