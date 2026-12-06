# REFERENCE ONLY: Microsoft Word PDF Reflow via COM (desktop; not a server option).
# Word shows a modal "Word will now convert your PDF..." prompt that DisplayAlerts does not suppress.
# A watcher job clicks OK on that prompt, restricted to the Word process this script started.
param([string]$Pdf, [string]$OutDocx)
$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object Id)
$word = New-Object -ComObject Word.Application
$word.Visible = $true   # hidden Word never showed the reflow prompt and hung
$word.DisplayAlerts = 0
$mine = Get-Process WINWORD | Where-Object { $before -notcontains $_.Id } | Select-Object -First 1
"my Word pid: $($mine.Id)"
$watcher = Start-Job -ArgumentList $mine.Id -ScriptBlock {
  param($procId)
  Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
  $A = [System.Windows.Automation.AutomationElement]
  $cond = New-Object System.Windows.Automation.PropertyCondition($A::ProcessIdProperty, $procId)
  for ($i = 0; $i -lt 1200; $i++) {
    $wins = $A::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, $cond)
    foreach ($w in $wins) {
      $btns = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants,
        (New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)))
      foreach ($b in $btns) {
        if (@('OK','Yes','Open') -contains $b.Current.Name) {
          "clicked $($b.Current.Name) in window '$($w.Current.Name)'"
          $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
        }
      }
    }
    Start-Sleep -Milliseconds 500
  }
}
try {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  $doc = $word.Documents.Open($Pdf, $false, $true, $false)
  $doc.SaveAs2($OutDocx, 16)
  $doc.Close($false)
  "Word reflow done in {0:N1}s" -f $sw.Elapsed.TotalSeconds
} finally {
  $word.Quit()
  Stop-Job $watcher; Receive-Job $watcher; Remove-Job $watcher
}
