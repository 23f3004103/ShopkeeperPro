// Charts functionality for Shopkeeper App
(function() {
    'use strict';

    // Chart configuration defaults
    const chartDefaults = {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
            legend: {
                position: 'top',
                labels: {
                    usePointStyle: true,
                    padding: 20
                }
            }
        },
        scales: {
            y: {
                beginAtZero: true,
                grid: {
                    color: 'rgba(0, 0, 0, 0.1)'
                }
            },
            x: {
                grid: {
                    color: 'rgba(0, 0, 0, 0.1)'
                }
            }
        }
    };

    // Color schemes
    const colorSchemes = {
        primary: ['#3498db', '#2980b9', '#5dade2', '#85c1e9', '#aed6f1'],
        success: ['#27ae60', '#2ecc71', '#58d68d', '#82e0aa', '#a9dfbf'],
        warning: ['#f39c12', '#e67e22', '#f8c471', '#fad7a0', '#fdeaa7'],
        danger: ['#e74c3c', '#c0392b', '#ec7063', '#f1948a', '#f5b7b1'],
        mixed: ['#3498db', '#27ae60', '#f39c12', '#e74c3c', '#9b59b6']
    };

    // Initialize charts after window load to ensure CSS has applied and canvases have sizes
    window.addEventListener('load', function() {
        initializeDashboardCharts();
        initializeAnalyticsCharts();
    });

    function initializeDashboardCharts() {
        // Sales trend chart
        const salesTrendChart = document.getElementById('salesTrendChart');
        if (salesTrendChart) {
            let parsedDaily = window.dailySalesData;
            if ((!parsedDaily || !Array.isArray(parsedDaily)) && window.dailySalesDataRaw) {
                try { parsedDaily = JSON.parse(window.dailySalesDataRaw); } catch(e) { parsedDaily = window.dailySalesData || []; }
            }
            // ensure canvas has height before creating chart
            if (salesTrendChart.clientHeight > 0 && Array.isArray(parsedDaily)) {
                createSalesTrendChart(salesTrendChart, parsedDaily);
            }
        }

        // Payment method distribution
        const paymentChart = document.getElementById('paymentMethodChart');
        if (paymentChart) {
            let pmData = window.paymentMethodData;
            if ((!pmData || !Array.isArray(pmData)) && window.paymentMethodDataRaw) {
                try { pmData = JSON.parse(window.paymentMethodDataRaw); } catch(e) { pmData = window.paymentMethodData || []; }
            }
            if (paymentChart.clientHeight > 0 && Array.isArray(pmData)) {
                createPaymentMethodChart(paymentChart, pmData);
            }
        }

        // Category performance
        const categoryChart = document.getElementById('categoryPerformanceChart');
        if (categoryChart) {
            let catData = window.categoryPerformanceData;
            if ((!catData || !Array.isArray(catData)) && window.categoryPerformanceDataRaw) {
                try { catData = JSON.parse(window.categoryPerformanceDataRaw); } catch(e) { catData = window.categoryPerformanceData || []; }
            }
            if (categoryChart.clientHeight > 0 && Array.isArray(catData)) {
                createCategoryPerformanceChart(categoryChart, catData);
            }
        }

        // Stock status
        const stockChart = document.getElementById('stockStatusChart');
        if (stockChart) {
            createStockStatusChart(stockChart);
        }
    }

    function initializeAnalyticsCharts() {
        // Sales analytics chart
        const analyticsChart = document.getElementById('salesAnalyticsChart');
        if (analyticsChart && window.salesTrendData) {
            const parsedSalesTrend = (typeof window.salesTrendData === 'string') ? JSON.parse(window.salesTrendData) : window.salesTrendData;
            createAnalyticsChart(analyticsChart, parsedSalesTrend);
        }

        // Hourly pattern chart
        const hourlyChart = document.getElementById('hourlyPatternChart');
        if (hourlyChart && window.hourlyPatternData) {
            createHourlyPatternChart(hourlyChart, window.hourlyPatternData);
        }

        // Customer analytics
        const customerChart = document.getElementById('topCustomersChart');
        if (customerChart && window.topCustomersData) {
            createTopCustomersChart(customerChart, window.topCustomersData);
        }

        // Monthly purchases chart
        const monthlyChart = document.getElementById('monthlyPurchasesChart');
        if (monthlyChart && window.monthlyPurchasesData) {
            const parsedMonthly = (typeof window.monthlyPurchasesData === 'string') ? JSON.parse(window.monthlyPurchasesData) : window.monthlyPurchasesData;
            createMonthlyPurchasesChart(monthlyChart, parsedMonthly);
        }
    }

    function createSalesTrendChart(canvas, data) {
        const ctx = canvas.getContext('2d');
        
        new Chart(ctx, {
            type: 'line',
            data: {
                labels: data.map(item => formatDate(item.date)),
                datasets: [{
                    label: 'Daily Sales',
                    data: data.map(item => item.amount),
                    borderColor: colorSchemes.primary[0],
                    backgroundColor: colorSchemes.primary[0] + '20',
                    borderWidth: 3,
                    fill: true,
                    tension: 0.4,
                    pointBackgroundColor: colorSchemes.primary[0],
                    pointBorderColor: '#fff',
                    pointBorderWidth: 2,
                    pointRadius: 6,
                    pointHoverRadius: 8
                }]
            },
            options: {
                ...chartDefaults,
                plugins: {
                    ...chartDefaults.plugins,
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return 'Sales: Rs ' + context.parsed.y.toLocaleString();
                            }
                        }
                    }
                },
                scales: {
                    ...chartDefaults.scales,
                    y: {
                        ...chartDefaults.scales.y,
                        ticks: {
                            callback: function(value) {
                                return 'Rs ' + value.toLocaleString();
                            }
                        }
                    }
                }
            }
        });
    }

    function createPaymentMethodChart(canvas, data) {
        const ctx = canvas.getContext('2d');
        
        new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: data.map(item => {
                    const pm = item.payment_method || 'unknown';
                    return pm.charAt(0).toUpperCase() + pm.slice(1);
                }),
                datasets: [{
                    data: data.map(item => item.total),
                    backgroundColor: colorSchemes.mixed,
                    borderWidth: 2,
                    borderColor: '#fff'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'right',
                        labels: {
                            usePointStyle: true,
                            padding: 20
                        }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const total = context.dataset.data.reduce((sum, val) => sum + val, 0);
                                const percentage = ((context.parsed / total) * 100).toFixed(1);
                                return context.label + ': Rs ' + context.parsed.toLocaleString() + ' (' + percentage + '%)';
                            }
                        }
                    }
                }
            }
        });
    }

    function createCategoryPerformanceChart(canvas, data) {
        const ctx = canvas.getContext('2d');
        
        new Chart(ctx, {
            type: 'bar',
            data: {
                labels: data.map(item => item.category),
                datasets: [{
                    label: 'Revenue',
                    data: data.map(item => item.revenue),
                    backgroundColor: colorSchemes.success[0] + '80',
                    borderColor: colorSchemes.success[0],
                    borderWidth: 1
                }]
            },
            options: {
                ...chartDefaults,
                indexAxis: 'y',
                plugins: {
                    ...chartDefaults.plugins,
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return 'Revenue: Rs ' + context.parsed.x.toLocaleString();
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        beginAtZero: true,
                        ticks: {
                            callback: function(value) {
                                return 'Rs ' + value.toLocaleString();
                            }
                        }
                    },
                    y: {
                        grid: {
                            display: false
                        }
                    }
                }
            }
        });
    }

    function createStockStatusChart(canvas) {
        const ctx = canvas.getContext('2d');
        
        // Sample data - in real app, this would come from server
        const data = [
            { status: 'In Stock', count: 150 },
            { status: 'Low Stock', count: 25 },
            { status: 'Out of Stock', count: 8 }
        ];
        
        new Chart(ctx, {
            type: 'pie',
            data: {
                labels: data.map(item => item.status),
                datasets: [{
                    data: data.map(item => item.count),
                    backgroundColor: [
                        colorSchemes.success[0],
                        colorSchemes.warning[0],
                        colorSchemes.danger[0]
                    ],
                    borderWidth: 2,
                    borderColor: '#fff'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: {
                            usePointStyle: true,
                            padding: 20
                        }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return context.label + ': ' + context.parsed + ' items';
                            }
                        }
                    }
                }
            }
        });
    }

    function createAnalyticsChart(canvas, data) {
        const ctx = canvas.getContext('2d');
        
        new Chart(ctx, {
            type: 'line',
            data: {
                labels: data.map(item => formatDate(item.date)),
                datasets: [
                    {
                        label: 'Sales Amount',
                        data: data.map(item => item.amount),
                        borderColor: colorSchemes.primary[0],
                        backgroundColor: colorSchemes.primary[0] + '20',
                        yAxisID: 'y',
                        tension: 0.4,
                        fill: true
                    },
                    {
                        label: 'Transaction Count',
                        data: data.map(item => item.count),
                        borderColor: colorSchemes.success[0],
                        backgroundColor: colorSchemes.success[0] + '20',
                        yAxisID: 'y1',
                        tension: 0.4
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: {
                    mode: 'index',
                    intersect: false
                },
                plugins: {
                    legend: {
                        position: 'top'
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                if (context.datasetIndex === 0) {
                                    return 'Sales: Rs ' + context.parsed.y.toLocaleString();
                                } else {
                                    return 'Transactions: ' + context.parsed.y;
                                }
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        display: true,
                        title: {
                            display: true,
                            text: 'Date'
                        }
                    },
                    y: {
                        type: 'linear',
                        display: true,
                        position: 'left',
                        title: {
                            display: true,
                            text: 'Sales Amount (Rs)'
                        },
                        ticks: {
                            callback: function(value) {
                                return 'Rs ' + value.toLocaleString();
                            }
                        }
                    },
                    y1: {
                        type: 'linear',
                        display: true,
                        position: 'right',
                        title: {
                            display: true,
                            text: 'Transaction Count'
                        },
                        grid: {
                            drawOnChartArea: false
                        }
                    }
                }
            }
        });
    }

    function createHourlyPatternChart(canvas, data) {
        const ctx = canvas.getContext('2d');
        
        new Chart(ctx, {
            type: 'bar',
            data: {
                labels: data.map(item => formatHour(item.hour)),
                datasets: [{
                    label: 'Average Sales',
                    data: data.map(item => item.avg_amount),
                    backgroundColor: colorSchemes.primary[0] + '60',
                    borderColor: colorSchemes.primary[0],
                    borderWidth: 1,
                    borderRadius: 4
                }]
            },
            options: {
                ...chartDefaults,
                plugins: {
                    ...chartDefaults.plugins,
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return 'Avg Sales: Rs ' + context.parsed.y.toFixed(2);
                            }
                        }
                    }
                },
                scales: {
                    ...chartDefaults.scales,
                    y: {
                        ...chartDefaults.scales.y,
                        ticks: {
                            callback: function(value) {
                                return 'Rs ' + value.toFixed(0);
                            }
                        }
                    }
                }
            }
        });
    }

    function createTopCustomersChart(canvas, data) {
        const ctx = canvas.getContext('2d');
        
        new Chart(ctx, {
            type: 'horizontalBar',
            data: {
                labels: data.map(item => item.customer_name),
                datasets: [{
                    label: 'Total Spent',
                    data: data.map(item => item.total_spent),
                    backgroundColor: colorSchemes.success[0] + '80',
                    borderColor: colorSchemes.success[0],
                    borderWidth: 1
                }]
            },
            options: {
                ...chartDefaults,
                indexAxis: 'y',
                plugins: {
                    ...chartDefaults.plugins,
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return 'Total Spent: Rs ' + context.parsed.x.toLocaleString();
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        beginAtZero: true,
                        ticks: {
                            callback: function(value) {
                                return 'Rs ' + value.toLocaleString();
                            }
                        }
                    },
                    y: {
                        grid: {
                            display: false
                        }
                    }
                }
            }
        });
    }

    function createMonthlyPurchasesChart(canvas, data) {
        const ctx = canvas.getContext('2d');
        
        new Chart(ctx, {
            type: 'line',
            data: {
                labels: data.map(item => formatMonth(item.month)),
                datasets: [{
                    label: 'Monthly Purchases',
                    data: data.map(item => item.amount),
                    borderColor: colorSchemes.primary[0],
                    backgroundColor: colorSchemes.primary[0] + '20',
                    borderWidth: 2,
                    fill: true,
                    tension: 0.4,
                    pointBackgroundColor: colorSchemes.primary[0],
                    pointBorderColor: '#fff',
                    pointBorderWidth: 2,
                    pointRadius: 4
                }]
            },
            options: {
                ...chartDefaults,
                plugins: {
                    ...chartDefaults.plugins,
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return 'Purchases: Rs ' + context.parsed.y.toLocaleString();
                            }
                        }
                    }
                },
                scales: {
                    ...chartDefaults.scales,
                    y: {
                        ...chartDefaults.scales.y,
                        ticks: {
                            callback: function(value) {
                                return 'Rs ' + value.toLocaleString();
                            }
                        }
                    }
                }
            }
        });
    }

    // Utility functions
    function formatDate(dateString) {
        const date = new Date(dateString);
        return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
    }

    function formatMonth(monthString) {
        const [year, month] = monthString.split('-');
        const date = new Date(year, month - 1);
        return date.toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
    }

    function formatHour(hour) {
        const hourNum = parseInt(hour);
        const period = hourNum >= 12 ? 'PM' : 'AM';
        const displayHour = hourNum === 0 ? 12 : (hourNum > 12 ? hourNum - 12 : hourNum);
        return `${displayHour} ${period}`;
    }

    // Real-time chart updates
    function updateDashboardCharts() {
        // Fetch latest dashboard data and update charts
        fetch('/api/analytics/dashboard')
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    updateSalesMetrics(data.data);
                }
            })
            .catch(error => {
                console.error('Chart update error:', error);
            });
    }

    function updateSalesMetrics(data) {
        // Update dashboard metrics
        const elements = {
            'sales-today': data.sales.today,
            'sales-week': data.sales.week,
            'sales-month': data.sales.month,
            'txn-today': data.transactions.today,
            'txn-week': data.transactions.week,
            'low-stock': data.inventory.low_stock_count,
            'out-stock': data.inventory.out_of_stock_count,
            'credit-outstanding': data.credit.total_outstanding,
            'overdue-accounts': data.credit.overdue_accounts
        };

        Object.keys(elements).forEach(id => {
            const element = document.getElementById(id);
            if (element) {
                if (id.includes('sales') || id.includes('credit-outstanding')) {
                    element.textContent = 'Rs ' + elements[id].toLocaleString();
                } else {
                    element.textContent = elements[id].toLocaleString();
                }
            }
        });
    }

    // Auto-refresh charts every 5 minutes
    setInterval(updateDashboardCharts, 5 * 60 * 1000);

    // Export for global use
    window.Charts = {
        createSalesTrendChart,
        createPaymentMethodChart,
        createCategoryPerformanceChart,
        createStockStatusChart,
        updateDashboardCharts,
        colorSchemes
    };

})();

