# Test Queries for Resonance Engine
# This script tests various aspects of the engine's capabilities

Write-Host "=" * 80 -ForegroundColor Cyan
Write-Host "RESONANCE ENGINE - CAPABILITY TESTING" -ForegroundColor Cyan
Write-Host "=" * 80 -ForegroundColor Cyan
Write-Host ""

$baseUri = "http://localhost:5000"

function Test-Query {
    param(
        [string]$TestName,
        [string]$Query,
        [string]$Category
    )
    
    Write-Host ""
    Write-Host "[$Category] $TestName" -ForegroundColor Yellow
    Write-Host "Query: $Query" -ForegroundColor Gray
    
    try {
        $body = @{
            query = $Query
        } | ConvertTo-Json
        
        $response = Invoke-RestMethod -Method Post -Uri "$baseUri/query" -ContentType "application/json" -Body $body
        
        if ($response.results.Count -gt 0) {
            Write-Host "✓ Found $($response.results.Count) results" -ForegroundColor Green
            $topResult = $response.results[0]
            Write-Host "  Top resonance: $([math]::Round($topResult.resonance_strength, 3))" -ForegroundColor Cyan
            Write-Host "  Type: $($topResult.resonance_type)" -ForegroundColor Cyan
            
            return @{
                success      = $true
                count        = $response.results.Count
                topResonance = $topResult.resonance_strength
            }
        }
        else {
            Write-Host "✗ No results found" -ForegroundColor Red
            return @{
                success      = $false
                count        = 0
                topResonance = 0
            }
        }
    }
    catch {
        Write-Host "✗ Error: $($_.Exception.Message)" -ForegroundColor Red
        return @{
            success = $false
            error   = $_.Exception.Message
        }
    }
}

# Test Categories
Write-Host "Starting test suite..." -ForegroundColor Cyan
Write-Host ""

# 1. Basic Recall Tests (Simple factual questions)
Write-Host "`n=== BASIC RECALL TESTS ===" -ForegroundColor Magenta
$test1 = Test-Query -TestName "SQL Definition" -Query "Qu'est-ce que le langage SQL ?" -Category "RECALL"
$test2 = Test-Query -TestName "Cursor Concept" -Query "Qu'est-ce qu'un curseur en base de données ?" -Category "RECALL"
$test3 = Test-Query -TestName "PL/SQL Definition" -Query "Qu'est-ce que PL/SQL ?" -Category "RECALL"

# 2. Semantic Understanding Tests (Conceptual questions)
Write-Host "`n=== SEMANTIC UNDERSTANDING TESTS ===" -ForegroundColor Magenta
$test4 = Test-Query -TestName "Purpose Understanding" -Query "Pourquoi utilise-t-on des curseurs dans les bases de données ?" -Category "SEMANTIC"
$test5 = Test-Query -TestName "Comparison" -Query "Quelle est la différence entre SQL et PL/SQL ?" -Category "SEMANTIC"
$test6 = Test-Query -TestName "Application" -Query "Comment interroger une base de données ?" -Category "SEMANTIC"

# 3. Cross-Chapter Reasoning
Write-Host "`n=== CROSS-CHAPTER REASONING ===" -ForegroundColor Magenta
$test7 = Test-Query -TestName "Integration Question" -Query "Comment utiliser SQL avec PL/SQL ?" -Category "REASONING"
$test8 = Test-Query -TestName "Workflow Question" -Query "Quelles sont les étapes pour créer et utiliser un curseur ?" -Category "REASONING"

# 4. Query Variation Tests (Synonyms, different phrasing)
Write-Host "`n=== QUERY VARIATION TESTS ===" -ForegroundColor Magenta
$test9 = Test-Query -TestName "Synonym Test 1" -Query "C est quoi un curseur ?" -Category "VARIATION"
$test10 = Test-Query -TestName "Synonym Test 2" -Query "Définir SQL" -Category "VARIATION"
$test11 = Test-Query -TestName "Alternative Phrasing" -Query "Les curseurs de base de données" -Category "VARIATION"

# 5. Edge Cases / Potential Weaknesses
Write-Host "`n=== EDGE CASE TESTS ===" -ForegroundColor Magenta
$test12 = Test-Query -TestName "Vague Query" -Query "base de données" -Category "EDGE"
$test13 = Test-Query -TestName "Unrelated Query" -Query "Comment programmer en Python ?" -Category "EDGE"
$test14 = Test-Query -TestName "Complex Query" -Query "Expliquer la gestion des transactions avec curseurs implicites et explicites en PL/SQL" -Category "EDGE"

# Summary
Write-Host "`n" 
Write-Host "=" * 80 -ForegroundColor Cyan
Write-Host "TEST SUMMARY" -ForegroundColor Cyan
Write-Host "=" * 80 -ForegroundColor Cyan

$allTests = @($test1, $test2, $test3, $test4, $test5, $test6, $test7, $test8, $test9, $test10, $test11, $test12, $test13, $test14)
$successCount = ($allTests | Where-Object { $_.success -eq $true }).Count
$totalTests = $allTests.Count

Write-Host "Total Tests: $totalTests"
Write-Host "Successful: $successCount" -ForegroundColor Green
Write-Host "Failed: $($totalTests - $successCount)" -ForegroundColor Red
Write-Host "Success Rate: $([math]::Round(($successCount / $totalTests) * 100, 1))%" 
Write-Host ""
