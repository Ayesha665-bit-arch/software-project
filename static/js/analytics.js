// Chart.js visualizations for production and consumption trends
document.addEventListener('DOMContentLoaded', () => {
    const chartCtx = document.getElementById('analyticsChart');
    if (!chartCtx) return; // Only run on analytics page
    
    let currentChart = null;
    const filterButtons = document.querySelectorAll('.filter-btn');
    
    function fetchChartData(timeframe = 'daily') {
        fetch(`/api/analytics/data?range=${timeframe}`)
            .then(res => res.json())
            .then(data => {
                renderChart(data, timeframe);
            })
            .catch(err => {
                console.error("Error fetching analytics data:", err);
                showToast("Failed to fetch analytics datasets", "error");
            });
    }
    
    function renderChart(data, timeframe) {
        if (currentChart) {
            currentChart.destroy();
        }
        
        let barPercentage = 0.6;
        let categoryPercentage = 0.8;
        if (timeframe === 'daily') {
            barPercentage = 0.8;
            categoryPercentage = 0.9;
        }
        
        currentChart = new Chart(chartCtx, {
            type: 'bar',
            data: {
                labels: data.labels,
                datasets: [
                    {
                        label: 'Solar Production (kWh)',
                        data: data.production,
                        backgroundColor: 'rgba(251, 191, 36, 0.75)', // Solar Yellow
                        borderColor: '#fbbf24',
                        borderWidth: 1.5,
                        borderRadius: 6,
                        barPercentage: barPercentage,
                        categoryPercentage: categoryPercentage
                    },
                    {
                        label: 'Home Consumption (kWh)',
                        data: data.consumption,
                        backgroundColor: 'rgba(167, 139, 250, 0.4)', // Purple
                        borderColor: '#a78bfa',
                        borderWidth: 1.5,
                        borderRadius: 6,
                        barPercentage: barPercentage,
                        categoryPercentage: categoryPercentage
                    },
                    {
                        label: 'Exported Energy (kWh)',
                        data: data.export,
                        type: 'line',
                        borderColor: '#34d399', // Green
                        backgroundColor: 'transparent',
                        borderWidth: 2,
                        pointRadius: timeframe === 'daily' ? 1.5 : 3,
                        tension: 0.3
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'top',
                        labels: {
                            color: '#e5e7eb', // Slate-200
                            font: {
                                family: 'Outfit',
                                size: 12
                            }
                        }
                    },
                    tooltip: {
                        backgroundColor: '#1f2937',
                        titleColor: '#f9fafb',
                        bodyColor: '#e5e7eb',
                        borderColor: 'rgba(255,255,255,0.08)',
                        borderWidth: 1,
                        titleFont: { family: 'Outfit', weight: 'bold' },
                        bodyFont: { family: 'Outfit' },
                        callbacks: {
                            label: function(context) {
                                return ` ${context.dataset.label}: ${context.raw.toFixed(1)} kWh`;
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: {
                            color: 'rgba(255, 255, 255, 0.04)'
                        },
                        ticks: {
                            color: '#9ca3af',
                            font: { family: 'Outfit', size: 10 }
                        }
                    },
                    y: {
                        grid: {
                            color: 'rgba(255, 255, 255, 0.04)'
                        },
                        ticks: {
                            color: '#9ca3af',
                            font: { family: 'Outfit', size: 11 }
                        },
                        title: {
                            display: true,
                            text: 'Energy (kWh)',
                            color: '#9ca3af',
                            font: { family: 'Outfit', size: 12 }
                        }
                    }
                }
            }
        });
    }
    
    // Bind Tab Click listeners
    filterButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            filterButtons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            
            const range = btn.dataset.range;
            fetchChartData(range);
        });
    });
    
    // Initial fetch on page load
    fetchChartData('daily');
});
