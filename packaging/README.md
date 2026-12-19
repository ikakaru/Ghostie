# Run Ghostie with Windows package identity

Microsoft’s [notification listener guide](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/app-notifications/notification-listener) specifies a package capability and a separate Windows permission check. The standalone PyInstaller executable has no package manifest. For the documented path, launch **Ghostie** from Start after registering a development layout or installing a signed MSIX.

[AppxManifest.xml](AppxManifest.xml) declares the [notification listener capability](https://learn.microsoft.com/en-us/uwp/schemas/appxpackage/uapmanifestschema/element-uap3-capability-manual) and `runFullTrust` for the ordinary desktop process. Ghostie runs as the signed-in user. The [startup task](https://learn.microsoft.com/en-us/uwp/api/windows.applicationmodel.startuptask) starts disabled. Registration alone never authorizes reading notifications.

## Test locally

Use Windows 10 build 17763 or later or Windows 11, a local NTFS folder writable only by trusted users, and Windows PowerShell under your normal user account. [Loose file registration](https://learn.microsoft.com/en-us/windows/apps/develop/testing/loose-file-registration) is for development. It requires Developer Mode, a [machine-wide setting](https://learn.microsoft.com/en-us/windows/apps/dev-tools/winapp-cli/security). If Developer Mode is unavailable, use the signed package route below. Ghostie does not change this setting.

1. Follow the [project setup](../README.md) and run `.\build.bat` from the project root. To stage an existing `dist\Ghostie.exe`, run the first command below. The script copies the executable, writes the manifest with the executable’s processor architecture, and creates three Start menu images. It leaves registration to you.
2. Quit any running instance through its tray menu. Check that `dist\GhostieApp` contains only the intended files before registering it.

   ```powershell
   .\.venv\Scripts\python.exe .\packaging\stage.py
   Get-ChildItem -LiteralPath .\dist\GhostieApp -Recurse
   Add-AppxPackage -Register .\dist\GhostieApp\AppxManifest.xml -ErrorAction Stop
   Get-AppxPackage -Name Ghostie.LittleGhost |
       Select-Object PackageFamilyName, Version, IsDevelopmentMode, InstallLocation
   ```

3. Verify that the install location points at this build. Keep the registered directory in place. Choose **Start → Ghostie** to launch that package, or use its app ID.

   ```powershell
   $app = Get-AppxPackage -Name Ghostie.LittleGhost
   if ($app) {
       Start-Process -FilePath explorer.exe -ArgumentList "shell:AppsFolder\$($app.PackageFamilyName)!Ghostie"
   }
   ```

4. Start live monitoring and respond to any Windows permission prompt yourself. Windows grants broad access to notifications. Ghostie filters locally for the selected Discord source. A denied or unavailable listener leaves live capture inactive. Check **Settings → Privacy & security → Notifications** on Windows 11 or **Settings → Privacy → Notifications** on Windows 10, then retry. Device policy can restrict access.
5. Verify end to end with a new Discord mention that produces a visible Windows notification and matches your filters. Confirm that Ghostie shows **Captured**. Dismissing the Windows notification should leave the saved entry intact. Capture depends on what Windows exposes while monitoring.

## Data, updates and removal

The package has its own [local data folder](https://learn.microsoft.com/en-us/windows/msix/msix-troubleshooting-guide). To locate it, use the installed package family name.

```powershell
$app = Get-AppxPackage -Name Ghostie.LittleGhost
if ($app) {
    Join-Path $env:LOCALAPPDATA "Packages\$($app.PackageFamilyName)\LocalState"
}
```

Export any history you want to keep **outside** the package’s data folder before removal. Regular uninstall can erase package data. Keep exports private. Do not place a database, settings, exports, or signing credentials in the build layout.

To update a development build, quit Ghostie, rebuild, stage with a version higher than the installed version, and [register the same layout again](https://learn.microsoft.com/en-us/windows/msix/desktop/desktop-to-uwp-manual-conversion). Keep the same package name and publisher. For example, to update from 1.0.0.0, run

```powershell
.\build.bat
.\.venv\Scripts\python.exe .\packaging\stage.py --version 1.0.1.0
Add-AppxPackage -Register .\dist\GhostieApp\AppxManifest.xml -ErrorAction Stop
```

To unregister this exact development layout, exit Ghostie first. The following command asks for confirmation and [preserves its application data](https://learn.microsoft.com/en-us/powershell/module/appx/remove-appxpackage). Omit `-PreserveApplicationData` only if you also intend to remove that data.

```powershell
$layout = (Resolve-Path -LiteralPath .\dist\GhostieApp).Path
Get-AppxPackage -Name Ghostie.LittleGhost |
    Where-Object { $_.IsDevelopmentMode -and $_.InstallLocation -eq $layout } |
    Remove-AppxPackage -PreserveApplicationData -Confirm
```

## Build a signed MSIX for distribution

Use a Windows SDK developer shell with [MakeAppx](https://learn.microsoft.com/en-us/windows/msix/package/create-app-package-with-makeappx-tool) and [SignTool](https://learn.microsoft.com/en-us/windows/msix/package/sign-app-package-using-signtool). Set `Identity Publisher` in the source manifest to the exact subject of your trusted code-signing certificate before staging. Use a unique package version. A different publisher changes the package family and therefore its data folder.

```powershell
.\.venv\Scripts\python.exe .\packaging\stage.py
MakeAppx.exe pack /d .\dist\GhostieApp /p .\dist\Ghostie.msix
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed.' }
$thumbprint = Read-Host 'Certificate thumbprint in your personal certificate store'
SignTool.exe sign /fd SHA256 /sha1 $thumbprint .\dist\Ghostie.msix
if ($LASTEXITCODE -ne 0) { throw 'Signing failed.' }
SignTool.exe verify /pa .\dist\Ghostie.msix
```

After successful verification, install the trusted MSIX with Windows App Installer and launch Ghostie from Start. Verify live capture on the intended machine. Keep private keys out of the project. No signing certificate is included.
