// Interactive live flow diagram and simulation controls
document.addEventListener('DOMContentLoaded', () => {
    const simToggle = document.getElementById('sim-toggle');
    let simInterval = null;
    
    // SVG elements
    const valSolar = document.getElementById('val-solar');
    const valHome = document.getElementById('val-home');
    const valBattery = document.getElementById('val-battery');
    const valGrid = document.getElementById('val-grid');
    const valBatteryPct = document.getElementById('val-battery-pct');
    
    const lineSolarHome = document.getElementById('line-solar-home');
    const lineSolarBattery = document.getElementById('line-solar-battery');
    const lineSolarGrid = document.getElementById('line-solar-grid');
    const lineBatteryHome = document.getElementById('line-battery-home');
    const lineGridHome = document.getElementById('line-grid-home');
    
    const dotSolarHome = document.getElementById('dot-solar-home');
    const dotSolarBattery = document.getElementById('dot-solar-battery');
    const dotSolarGrid = document.getElementById('dot-solar-grid');
    const dotBatteryHome = document.getElementById('dot-battery-home');
    const dotGridHome = document.getElementById('dot-grid-home');
    
    // Dashboard widgets outside SVG
    const widgetSolarVal = document.getElementById('widget-solar-val');
    const widgetHomeVal = document.getElementById('widget-home-val');
    const widgetBatteryVal = document.getElementById('widget-battery-val');
    const widgetBatteryPct = document.getElementById('widget-battery-pct');
    const widgetGridVal = document.getElementById('widget-grid-val');
    const widgetGridLabel = document.getElementById('widget-grid-label');
    const widgetBatteryLabel = document.getElementById('widget-battery-label');
    
    function updateDashboard(data) {
        // 1. Update text values inside the flow diagram
        if (valSolar) valSolar.textContent = `${data.solar_power_kw.toFixed(2)} kW`;
        if (valHome) valHome.textContent = `${data.home_power_kw.toFixed(2)} kW`;
        
        if (data.has_battery) {
            const batSign = data.battery_power_kw >= 0 ? '+' : '';
            if (valBattery) valBattery.textContent = `${batSign}${data.battery_power_kw.toFixed(2)} kW`;
            if (valBatteryPct) valBatteryPct.textContent = `${data.battery_charge_pct}%`;
        } else {
            if (valBattery) valBattery.textContent = 'N/A';
            if (valBatteryPct) valBatteryPct.textContent = 'No Battery';
        }
        
        const gridSign = data.grid_power_kw > 0 ? 'Export ' : 'Import ';
        const absGrid = Math.abs(data.grid_power_kw).toFixed(2);
        if (valGrid) valGrid.textContent = `${gridSign}${absGrid} kW`;
        
        // 2. Update dashboard card widgets outside the SVG
        if (widgetSolarVal) widgetSolarVal.textContent = `${data.solar_power_kw.toFixed(2)} kW`;
        if (widgetHomeVal) widgetHomeVal.textContent = `${data.home_power_kw.toFixed(2)} kW`;
        
        if (widgetBatteryVal && data.has_battery) {
            widgetBatteryVal.textContent = `${data.battery_power_kw.toFixed(2)} kW`;
            widgetBatteryPct.textContent = `(${data.battery_charge_pct}%)`;
            if (widgetBatteryLabel) {
                widgetBatteryLabel.textContent = data.battery_power_kw >= 0 ? 'BATTERY CHARGING' : 'BATTERY DISCHARGING';
            }
        }
        
        if (widgetGridVal) {
            widgetGridVal.textContent = `${Math.abs(data.grid_power_kw).toFixed(2)} kW`;
            if (widgetGridLabel) {
                widgetGridLabel.textContent = data.grid_power_kw >= 0 ? 'GRID EXPORT' : 'GRID IMPORT';
            }
            // colorize grid badge
            const gridCard = widgetGridVal.closest('.glass-card');
            if (gridCard) {
                const iconBox = gridCard.querySelector('.metric-icon');
                if (data.grid_power_kw >= 0) {
                    if (iconBox) {
                        iconBox.className = 'metric-icon green';
                        iconBox.innerHTML = '🔌'; // Export green icon
                    }
                } else {
                    if (iconBox) {
                        iconBox.className = 'metric-icon red';
                        iconBox.innerHTML = '⚡'; // Import red icon
                    }
                }
            }
        }
        
        // 3. Update flow lines and dot indicators inside SVG
        const flows = data.flows;
        
        // Solar to Home
        if (flows.solar_home) {
            lineSolarHome.classList.add('active-solar-home');
            dotSolarHome.style.display = 'block';
        } else {
            lineSolarHome.classList.remove('active-solar-home');
            dotSolarHome.style.display = 'none';
        }
        
        // Solar to Battery
        if (flows.solar_battery) {
            lineSolarBattery.classList.add('active-solar-home'); // Use solar yellow
            dotSolarBattery.style.display = 'block';
        } else {
            lineSolarBattery.classList.remove('active-solar-home');
            dotSolarBattery.style.display = 'none';
        }
        
        // Solar to Grid
        if (flows.solar_grid) {
            lineSolarGrid.classList.add('active-solar-grid');
            dotSolarGrid.style.display = 'block';
        } else {
            lineSolarGrid.classList.remove('active-solar-grid');
            dotSolarGrid.style.display = 'none';
        }
        
        // Battery to Home / Home to Battery
        if (flows.battery_home) {
            // Discharging to home
            lineBatteryHome.classList.add('active-battery-home');
            dotBatteryHome.style.display = 'block';
            dotBatteryHome.classList.remove('reverse'); // move left to right (to home)
        } else if (flows.home_battery) {
            // Charging from excess
            lineBatteryHome.classList.add('active-battery-home');
            dotBatteryHome.style.display = 'block';
            dotBatteryHome.classList.add('reverse'); // move right to left (to battery)
        } else {
            lineBatteryHome.classList.remove('active-battery-home');
            dotBatteryHome.style.display = 'none';
        }
        
        // Grid to Home
        if (flows.grid_home) {
            lineGridHome.classList.add('active-grid-home');
            dotGridHome.style.display = 'block';
        } else {
            lineGridHome.classList.remove('active-grid-home');
            dotGridHome.style.display = 'none';
        }
    }
    
    function fetchTelemetry() {
        // Can simulate time shifting based on actual slider or hour
        const timeSlider = document.getElementById('time-override-slider');
        let queryParams = '';
        if (timeSlider) {
            queryParams = `?hour=${timeSlider.value}`;
        }
        
        fetch(`/api/dashboard/live${queryParams}`)
            .then(res => res.json())
            .then(data => {
                updateDashboard(data);
            })
            .catch(err => {
                console.error("Telemetry update error:", err);
            });
    }
    
    // Initial load
    fetchTelemetry();
    
    // Simulation Switch Toggle
    if (simToggle) {
        simToggle.addEventListener('change', () => {
            if (simToggle.checked) {
                showToast('Live telemetry simulation started', 'info');
                // Poll every 3 seconds
                simInterval = setInterval(fetchTelemetry, 3000);
            } else {
                showToast('Live telemetry simulation paused', 'info');
                if (simInterval) {
                    clearInterval(simInterval);
                    simInterval = null;
                }
            }
        });
        
        // Auto-start simulation for visual engagement
        simToggle.checked = true;
        simInterval = setInterval(fetchTelemetry, 3000);
    }
    
    // Time override slider interaction
    const timeSlider = document.getElementById('time-override-slider');
    const timeDisplay = document.getElementById('time-override-display');
    if (timeSlider && timeDisplay) {
        timeSlider.addEventListener('input', () => {
            const h = parseInt(timeSlider.value);
            const ampm = h >= 12 ? 'PM' : 'AM';
            const displayHour = h % 12 === 0 ? 12 : h % 12;
            timeDisplay.textContent = `${displayHour}:00 ${ampm}`;
            
            // Instantly fetch for new hour setting
            fetchTelemetry();
        });
    }
});
