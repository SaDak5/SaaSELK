Set-Location (Split-Path -Parent $PSScriptRoot)

function Check($label, [scriptblock]$test) {
    try {
        $r = & $test
        if ($r) { Write-Host "PASS  $label" -ForegroundColor Green }
        else    { Write-Host "FAIL  $label" -ForegroundColor Red }
    } catch {
        Write-Host "FAIL  $label  ($($_.Exception.Message))" -ForegroundColor Red
    }
}
function Health($name) { (docker inspect --format "{{.State.Health.Status}}" $name 2>$null) -eq "healthy" }

Write-Host "`n=== Tache 1 : Elasticsearch, Logstash, Kibana ===" -ForegroundColor Cyan
Check "Elasticsearch healthy"  { Health "logpulse-elasticsearch" }
Check "Elasticsearch repond 8.15.3" { (Invoke-RestMethod http://localhost:9200).version.number -eq "8.15.3" }
Check "Logstash healthy"       { Health "logpulse-logstash" }
Check "Logstash : 3 pipelines demarres" { (docker compose logs logstash 2>&1 | Select-String "Pipeline started").Count -ge 3 }
Check "Logstash voit les logs (/data/input)" { (docker compose exec -T logstash ls /data/input 2>$null | Measure-Object).Count -gt 0 }
Check "Kibana healthy"         { Health "logpulse-kibana" }
Check "Kibana disponible (API)" { (Invoke-RestMethod http://localhost:5601/api/status).status.overall.level -eq "available" }

Write-Host "`n=== Tache 2 : Mongo, Redis, Flask, reseau, volumes ===" -ForegroundColor Cyan
Check "MongoDB healthy" { Health "logpulse-mongodb" }
Check "Redis healthy"   { Health "logpulse-redis" }
Check "Webapp healthy"  { Health "logpulse-webapp" }
Check "Flask /health = ok (ES + Mongo + Redis)" { (Invoke-RestMethod http://localhost:8000/health).status -eq "ok" }
Check "Reseau logpulse_logpulse-net" { (docker network ls --format "{{.Name}}") -contains "logpulse_logpulse-net" }
Check "4 volumes persistants" { (docker volume ls --format "{{.Name}}" | Select-String "logpulse_(es|logstash|mongo|redis)_data").Count -eq 4 }

Write-Host "`n=== Tache 3 : Index template ===" -ForegroundColor Cyan
Check "Template logs-template existe, priorite 500" { (Invoke-RestMethod http://localhost:9200/_index_template/logs-template).index_templates[0].index_template.priority -eq 500 }
Check "Mapping : response_time_ms en float" { (Invoke-RestMethod "http://localhost:9200/logs-*/_mapping/field/response_time_ms" | ConvertTo-Json -Depth 12) -match '"type":\s+"float"' }

Write-Host "`n=== Tache 4 : Donnees dans Elasticsearch ===" -ForegroundColor Cyan
Check "Au moins 1 index logs-*" { (Invoke-RestMethod "http://localhost:9200/_cat/indices/logs-*?format=json").Count -ge 1 }
Check "Documents indexes (count > 0)" { (Invoke-RestMethod "http://localhost:9200/logs-*/_count").count -gt 0 }
Check "Aucune erreur de parsing" { (Invoke-RestMethod "http://localhost:9200/logs-*/_count?q=tags:_csvparsefailure%20OR%20tags:_grokparsefailure%20OR%20tags:_dateparsefailure").count -eq 0 }

Write-Host "`nIndex et total :" -ForegroundColor Cyan
Invoke-RestMethod "http://localhost:9200/_cat/indices/logs-*?v&h=index,docs.count,health"
Write-Host "Reste a faire a la main : data view + Discover dans Kibana (tache 4)." -ForegroundColor Yellow