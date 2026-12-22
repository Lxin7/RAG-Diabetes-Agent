$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$src = Get-ChildItem (Join-Path $root 'thesis\*.docx') |
    Where-Object { $_.Name -notlike 'template_source*' } |
    Select-Object -First 1 -ExpandProperty FullName
$pdf = [System.IO.Path]::ChangeExtension($src, '.pdf')
$word = $null
$doc = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    Write-Output 'word_created'
    $doc = $word.Documents.Open($src)
    Write-Output 'document_opened'
    $count = $doc.TablesOfContents.Count
    Write-Output "toc_count=$count"
    if ($count -gt 0) {
        $doc.TablesOfContents.Item(1).Update()
        Write-Output 'toc_updated'
    }
    $doc.Fields.Update() | Out-Null
    Write-Output 'fields_updated'
    $doc.Save()
    Write-Output 'saved_docx'
    $doc.ExportAsFixedFormat($pdf, 17)
    Write-Output 'exported_pdf'
    $doc.Close(0)
    $doc = $null
    Write-Output 'done'
} catch {
    Write-Output ('ERROR: ' + $_.Exception.Message)
    if ($_.Exception.InnerException) { Write-Output ('INNER: ' + $_.Exception.InnerException.Message) }
} finally {
    if ($doc) { try { $doc.Close(0) } catch {} }
    if ($word) { try { $word.Quit() } catch {} }
}
