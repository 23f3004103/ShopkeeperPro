// Theme management for Shopkeeper App
(function() {
    'use strict';

    const THEME_KEY = 'shopkeeper_theme';
    const THEMES = {
        light: {
            name: 'Light',
            icon: 'fa-sun'
        },
        dark: {
            name: 'Dark',
            icon: 'fa-moon'
        }
    };

    let currentTheme = 'light';

    // Initialize theme system
    document.addEventListener('DOMContentLoaded', function() {
        initializeTheme();
        createThemeToggle();
        updateChartDefaults();
    });

    function initializeTheme() {
        // Get saved theme or user preference
        const savedTheme = localStorage.getItem(THEME_KEY);
        const userTheme = document.body.dataset.userTheme;
        const systemTheme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
        
        currentTheme = savedTheme || userTheme || systemTheme;
        applyTheme(currentTheme);

        // Listen for system theme changes
        window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function(e) {
            if (!localStorage.getItem(THEME_KEY)) {
                const newTheme = e.matches ? 'dark' : 'light';
                applyTheme(newTheme);
            }
        });
    }

    function createThemeToggle() {
        // Check if theme toggle already exists
        if (document.getElementById('theme-toggle')) {
            return;
        }

        const toggle = document.createElement('button');
        toggle.id = 'theme-toggle';
        toggle.className = 'theme-toggle btn btn-primary rounded-circle position-fixed';
        toggle.style.cssText = `
            bottom: 20px;
            right: 20px;
            width: 50px;
            height: 50px;
            border: none;
            z-index: 1000;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
            transition: all 0.2s ease;
        `;
        
        updateToggleIcon(toggle);
        
        toggle.addEventListener('click', function() {
            toggleTheme();
        });

        toggle.addEventListener('mouseenter', function() {
            this.style.transform = 'scale(1.1)';
        });

        toggle.addEventListener('mouseleave', function() {
            this.style.transform = 'scale(1)';
        });

        document.body.appendChild(toggle);
    }

    function toggleTheme() {
        const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
        applyTheme(newTheme);
        saveTheme(newTheme);
        
        // Update user preference on server
        updateServerTheme(newTheme);
        
        // Show notification
        if (window.ShopApp && window.ShopApp.showNotification) {
            window.ShopApp.showNotification(
                `Switched to ${THEMES[newTheme].name.toLowerCase()} theme`, 
                'success', 
                2000
            );
        }
    }

    function applyTheme(theme) {
        currentTheme = theme;
        document.documentElement.setAttribute('data-theme', theme);
        document.body.setAttribute('data-theme', theme);
        
        updateToggleIcon();
        updateMetaThemeColor(theme);
        
        // Trigger custom event for other scripts
        document.dispatchEvent(new CustomEvent('themeChanged', {
            detail: { theme: theme }
        }));
    }

    function updateToggleIcon(toggleElement) {
        const toggle = toggleElement || document.getElementById('theme-toggle');
        if (!toggle) return;
        
        const theme = currentTheme;
        const nextTheme = theme === 'dark' ? 'light' : 'dark';
        const icon = THEMES[nextTheme].icon;
        
        toggle.innerHTML = `<i class="fas ${icon}"></i>`;
        toggle.setAttribute('title', `Switch to ${THEMES[nextTheme].name} theme`);
    }

    function updateMetaThemeColor(theme) {
        let metaThemeColor = document.querySelector('meta[name="theme-color"]');
        if (!metaThemeColor) {
            metaThemeColor = document.createElement('meta');
            metaThemeColor.name = 'theme-color';
            document.head.appendChild(metaThemeColor);
        }
        
        const colors = {
            light: '#2c3e50',
            dark: '#1a1a1a'
        };
        
        metaThemeColor.content = colors[theme];
    }

    function saveTheme(theme) {
        localStorage.setItem(THEME_KEY, theme);
    }

    function updateServerTheme(theme) {
        // Send theme preference to server
        fetch('/auth/set-theme', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/x-www-form-urlencoded',
            },
            body: `theme=${theme}`,
            credentials: 'same-origin'
        }).catch(error => {
            console.warn('Failed to save theme preference:', error);
        });
    }

    function updateChartDefaults() {
        // Update Chart.js defaults when theme changes
        document.addEventListener('themeChanged', function(e) {
            if (typeof Chart !== 'undefined') {
                const theme = e.detail.theme;
                const isDark = theme === 'dark';
                
                Chart.defaults.color = isDark ? '#e2e8f0' : '#2c3e50';
                Chart.defaults.borderColor = isDark ? '#4a5568' : '#dee2e6';
                Chart.defaults.backgroundColor = isDark ? '#2d3748' : '#ffffff';
                
                // Update existing charts
                Chart.instances.forEach(chart => {
                    chart.options.plugins.legend.labels.color = Chart.defaults.color;
                    chart.options.scales.x.ticks.color = Chart.defaults.color;
                    chart.options.scales.x.grid.color = Chart.defaults.borderColor;
                    if (chart.options.scales.y) {
                        chart.options.scales.y.ticks.color = Chart.defaults.color;
                        chart.options.scales.y.grid.color = Chart.defaults.borderColor;
                    }
                    chart.update();
                });
            }
        });
    }

    // Theme-aware color utilities
    function getThemeColor(colorName) {
        return getComputedStyle(document.documentElement)
            .getPropertyValue(`--${colorName}`)
            .trim();
    }

    function isThemeDark() {
        return currentTheme === 'dark';
    }

    // Auto-adjust theme based on time (optional feature)
    function enableAutoTheme() {
        const hour = new Date().getHours();
        const shouldBeDark = hour < 6 || hour > 20;
        const autoTheme = shouldBeDark ? 'dark' : 'light';
        
        if (currentTheme !== autoTheme) {
            applyTheme(autoTheme);
        }
    }

    // Print styles adjustment
    function handlePrintStyles() {
        window.addEventListener('beforeprint', function() {
            document.body.setAttribute('data-print', 'true');
        });
        
        window.addEventListener('afterprint', function() {
            document.body.removeAttribute('data-print');
        });
    }

    // Initialize print handling
    handlePrintStyles();

    // Accessibility: respect user's motion preferences
    function respectMotionPreferences() {
        const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
        
        function updateMotionPreference(e) {
            document.documentElement.setAttribute('data-motion', e.matches ? 'reduced' : 'full');
        }
        
        updateMotionPreference(prefersReducedMotion);
        prefersReducedMotion.addEventListener('change', updateMotionPreference);
    }

    respectMotionPreferences();

    // Export theme utilities
    window.ThemeManager = {
        getCurrentTheme: () => currentTheme,
        setTheme: applyTheme,
        toggleTheme,
        getThemeColor,
        isThemeDark,
        enableAutoTheme,
        themes: THEMES
    };

})();

