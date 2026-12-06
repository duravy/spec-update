# Clicks OK/Yes/Open on modal prompts of ONE given Word process (the one this spike started).
param([int]$ProcId, [int]$Seconds = 120)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [System.Windows.Automation.AutomationElement]
$cond = New-Object System.Windows.Automation.PropertyCondition($A::ProcessIdProperty, $ProcId)
$btnCond = New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
for ($i = 0; $i -lt $Seconds * 2; $i++) {
  if (-not (Get-Process -Id $ProcId -ErrorAction SilentlyContinue)) { "process gone"; break }
  foreach ($w in $A::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, $cond)) {
    foreach ($b in $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, $btnCond)) {
      if (@('OK','Yes','Open') -contains $b.Current.Name) {
        "clicked $($b.Current.Name)"
        $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
      }
    }
  }
  Start-Sleep -Milliseconds 500
}
