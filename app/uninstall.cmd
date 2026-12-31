@echo off
setlocal
reg delete "HKCU\Software\Google\Chrome\NativeMessagingHosts\local.videoqueue" /f
echo Remove VideoQueue in chrome://extensions/ and delete its folder in LocalAppData.
pause
