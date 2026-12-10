$ErrorActionPreference = "Continue"
Set-Location "D:\PRICEPATH_India_Project_v0.4.0\pricepath-india"
$log = "D:\PRICEPATH_India_Project_v0.4.0\pricepath-india\publish_verification.log"
"PRICEPATH PUBLISH VERIFICATION" | Out-File $log -Encoding utf8
"Started: $(Get-Date -Format o)" | Out-File $log -Append -Encoding utf8
$checks = @(
  @{Name="Frontend syntax"; Cmd="node --check web\app.js"},
  @{Name="Market library syntax"; Cmd="node --check web\lib\market-prices.js"},
  @{Name="Market route syntax"; Cmd="node --check web\api\vegetable-market.js"},
  @{Name="Shop API route syntax"; Cmd="node --check web\api\nonveg.js"},
  @{Name="Shop data library syntax"; Cmd="node --check web\lib\nonveg.js"},
  @{Name="AI route syntax"; Cmd="node --check web\api\ask.js"},
  @{Name="Market and location AI tests"; Cmd="node --test tests-js\market-prices.test.mjs tests-js\location-price-ask.test.mjs"},
  @{Name="Python compile"; Cmd="python -m compileall -q pricepath"},
  @{Name="Python tests"; Cmd="python -m pytest -q"}
)
$failed = 0
foreach ($check in $checks) {
  "---- $($check.Name) ----" | Out-File $log -Append -Encoding utf8
  Invoke-Expression $check.Cmd 2>&1 | Out-File $log -Append -Encoding utf8
  $code = $LASTEXITCODE
  if ($code -ne 0) {
    "FAILED exit=$code" | Out-File $log -Append -Encoding utf8
    $failed++
  } else {
    "PASS" | Out-File $log -Append -Encoding utf8
  }
}
if ($failed -gt 0) {
  "STOPPED: $failed check(s) failed; nothing was committed or pushed." | Out-File $log -Append -Encoding utf8
  exit 1
}

# Remove only this task's temporary diagnostics and patch scripts.
$temporary = @(
  "debug_hood.js","inspect_sources.cjs","inspect_ogd.cjs","inspect_ogd_details.cjs",
  "probe_agmarknet.cjs","probe_ogd_data.cjs","probe_ogd_hyderabad.cjs","probe_telangana_records.cjs",
  "vegetables-sprite.webp.b64","veg_tiles.zip.b64","veg_tiles.zip",
  "patch_vegetable_layer.py","patch_vegetable_parser.py","patch_vegetable_jsonld.py",
  "patch_vegetable_ui.py","patch_photo_manifest.py","patch_veg_ai_context.py",
  "patch_market_section.py","patch_market_app.py","patch_market_ask.js.py","patch_market_backend.py",
  "patch_produce_illustrations.py","patch_market_polish.py","clean_image_manifest.py",
  "fix_illustration_patcher.py","finish_working_model.py","fix_market_aliases.py",
  "patch_refresh_prices.py","patch_shop_market_compare.py","finish_refresh_state.py",
  "patch_nonveg_stale_fallback.py","prepare_release.py",
  "restore_photo_manifest_loader.py","stage_nonveg_api.py","tighten_publish_checks.py",
  "add_feed_diagnostics.py","add_diagnostics_temp.py",
  "patch_render_market_proxy.py","adjust_render_patch.py","fix_render_route_signature.py",
  "prepare_proxy_release.py","harden_location_ai.py",
  "update_location_contracts.py","finish_location_contracts.py",
  "analyse_snapshot.cjs","analyse_snapshot.mjs","probe_all_india.cjs","probe_hood_current.cjs",
  "fix_snapshot_report_date.py","fix_market_record_id.py","expand_food_coverage.py",
  "update_market_contract_test.py","dedupe_market_python_tests.py","update_nationwide_docs.py",
  "add_independent_hood_vegetable_feed.py","patch_hood_vegetable.py","fix_rupee_parser.py",
  "prefer_hyderabad_shop_prices.py","update_location_ai_test_hood.py","prepare_location_release.py",
  "fix_thousands_separator.py","finalize_publish_script.py",
  "fix_market_summary_count.py",
  "prioritize_market_context.py","inspect_bengaluru_onion.cjs","inspect_bengaluru_onion.mjs",
  "fix_harden_location_ai.py","fix_location_ai_patcher.py","fix_location_footnote.py","fix_location_patcher.py",
  "patch_location_aware_ai.py","patch_location_ui.py","patch_market_helpers.py",
  "patch_photo_credits_and_staple_art.py","fetch_produce_images.py","fetch_remaining_vegetable_images.py",
  "verify_process.json","verify_release.cjs","verify_deployment.cjs","clean_release_workspace.py",
  "prioritize_market_context.py","inspect_bengaluru_onion.cjs","inspect_bengaluru_onion.mjs",
  "fix_harden_location_ai.py","fix_location_ai_patcher.py","fix_location_footnote.py","fix_location_patcher.py",
  "patch_location_aware_ai.py","patch_location_ui.py","patch_market_helpers.py",
  "patch_photo_credits_and_staple_art.py","fetch_produce_images.py","fetch_remaining_vegetable_images.py",
  "verify_process.json","verify_release.cjs","verify_deployment.cjs","clean_release_workspace.py",
  "prioritize_market_context.py",
  "browser_smoke.cjs","browser_location_smoke.cjs",
  "verify_working_model.ps1","verify_release_local.ps1","verify_local.log"
)
foreach ($file in $temporary) {
  $path = Join-Path "scripts" $file
  if (Test-Path $path) { Remove-Item $path -Force -ErrorAction SilentlyContinue }
}

git add web\app.js web\index.html web\styles.css web\lib\nonveg.js web\lib\market-prices.js web\api\ask.js web\api\nonveg.js web\api\vegetable-market.js
git add web\data\market_prices_latest.json .github\workflows\refresh-nationwide-market-snapshot.yml scripts\refresh_market_snapshot.py
git add .github\workflows\ci.yml
git add web\assets\produce\manifest.json web\assets\produce\*.jpg
git add -u web\assets\produce
git add pricepath\api.py pricepath\services\explainer.py
git add docs\CONSUMER_VEGETABLE_PRICES.md
git add scripts\publish_after_tests.ps1 scripts\production_location_check.cjs
git add scripts\publish_after_tests.ps1 scripts\production_location_check.cjs
git add tests\test_agmarknet_proxy.py tests\test_market_report_contract.py tests-js\market-prices.test.mjs tests-js\location-price-ask.test.mjs
if ($LASTEXITCODE -ne 0) {
  "FAILED: git add" | Out-File $log -Append -Encoding utf8
  exit 1
}
git diff --cached --check 2>&1 | Out-File $log -Append -Encoding utf8
if ($LASTEXITCODE -ne 0) {
  "FAILED: staged diff check" | Out-File $log -Append -Encoding utf8
  exit 1
}
git status --short | Out-File $log -Append -Encoding utf8
git commit -m "Add nationwide location-aware food prices"
if ($LASTEXITCODE -ne 0) {
  "FAILED: git commit" | Out-File $log -Append -Encoding utf8
  exit 1
}
$head = (git rev-parse HEAD).Trim()
"COMMIT=$head" | Out-File $log -Append -Encoding utf8
git push origin main 2>&1 | Out-File $log -Append -Encoding utf8
if ($LASTEXITCODE -ne 0) {
  "FAILED: git push" | Out-File $log -Append -Encoding utf8
  exit 1
}
"PUSH=SUCCESS" | Out-File $log -Append -Encoding utf8
git status --short | Out-File $log -Append -Encoding utf8
"Finished: $(Get-Date -Format o)" | Out-File $log -Append -Encoding utf8
exit 0
