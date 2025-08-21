// Enhanced Shopkeeper App JavaScript
(function() {
    'use strict';

    // Initialize app when DOM is ready
    document.addEventListener('DOMContentLoaded', function() {
        initializeApp();
    });

    function initializeApp() {
        // Initialize all modules
        initTypeahead();
        initCartFunctionality();
        initItemManagement();
        initFormValidation();
        initTooltips();
        initThemeToggle();
        initMobileMenu();
        initCharts();
        initDataTables();
        initRealTimeUpdates();
    }

    // Utility functions
    function debounce(func, wait, immediate) {
        let timeout;
        return function executedFunction(...args) {
            const later = () => {
                timeout = null;
                if (!immediate) func.apply(this, args);
            };
            const callNow = immediate && !timeout;
            clearTimeout(timeout);
            timeout = setTimeout(later, wait);
            if (callNow) func.apply(this, args);
        };
    }

    function formatCurrency(amount) {
        return new Intl.NumberFormat('en-NP', {
            style: 'currency',
            currency: 'NPR',
            minimumFractionDigits: 2
        }).format(amount || 0);
    }

    function showNotification(message, type = 'info', duration = 3000) {
        const notification = document.createElement('div');
        notification.className = `alert alert-${type} alert-dismissible fade show position-fixed`;
        notification.style.cssText = 'top: 20px; right: 20px; z-index: 9999; min-width: 300px;';
        notification.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        document.body.appendChild(notification);
        
        // Auto dismiss
        setTimeout(() => {
            if (notification.parentNode) {
                notification.remove();
            }
        }, duration);
    }

    // Typeahead/Autocomplete functionality
    function initTypeahead() {
        const typeaheadInputs = document.querySelectorAll('[data-typeahead]');
        
        typeaheadInputs.forEach(input => {
            const url = input.getAttribute('data-typeahead');
            const resultsContainer = getOrCreateResultsContainer(input);
            let currentFocus = -1;
            
            const fetchSuggestions = debounce(function() {
                const query = input.value.trim();
                if (query.length < 2) {
                    hideResults();
                    return;
                }
                
                fetch(`${url}?q=${encodeURIComponent(query)}`)
                    .then(response => response.json())
                    .then(items => {
                        showResults(items);
                    })
                    .catch(error => {
                        console.error('Typeahead error:', error);
                        hideResults();
                    });
            }, 300);

            input.addEventListener('input', fetchSuggestions);
            input.addEventListener('focus', fetchSuggestions);
            
            input.addEventListener('keydown', function(e) {
                const results = resultsContainer.querySelectorAll('.typeahead-item');
                
                if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    currentFocus++;
                    setActive(results);
                } else if (e.key === 'ArrowUp') {
                    e.preventDefault();
                    currentFocus--;
                    setActive(results);
                } else if (e.key === 'Enter') {
                    e.preventDefault();
                    if (currentFocus > -1 && results[currentFocus]) {
                        results[currentFocus].click();
                    }
                } else if (e.key === 'Escape') {
                    hideResults();
                }
            });

            function getOrCreateResultsContainer(input) {
                let container = input.nextElementSibling;
                if (!container || !container.classList.contains('typeahead-results')) {
                    container = document.createElement('div');
                    container.className = 'typeahead-results position-absolute bg-white border rounded shadow-sm';
                    container.style.cssText = 'z-index: 1000; width: 100%; max-height: 300px; overflow-y: auto; display: none;';
                    input.parentNode.style.position = 'relative';
                    input.parentNode.insertBefore(container, input.nextSibling);
                }
                return container;
            }

            function showResults(items) {
                resultsContainer.innerHTML = '';

                // Normalize response to an array in case the API returns an object
                if (!Array.isArray(items)) {
                    if (!items) {
                        items = [];
                    } else if (items && Array.isArray(items.items)) {
                        items = items.items;
                    } else if (items && Array.isArray(items.data)) {
                        items = items.data;
                    } else if (items && Array.isArray(items.results)) {
                        items = items.results;
                    } else if (typeof items === 'object') {
                        // Try to coerce object to array
                        if (items.items && typeof items.items === 'object') items = Array.isArray(items.items) ? items.items : Object.values(items.items);
                        else if (items.data && typeof items.data === 'object') items = Array.isArray(items.data) ? items.data : Object.values(items.data);
                        else items = Object.values(items);
                    } else {
                        items = [];
                    }
                }

                if (items.length === 0) {
                    hideResults();
                    return;
                }

                items.forEach(item => {
                    const div = document.createElement('div');
                    div.className = 'typeahead-item p-2 border-bottom cursor-pointer';
                    div.style.cursor = 'pointer';
                    
                    if (url.includes('items')) {
                        div.innerHTML = `
                            <div class="d-flex justify-content-between align-items-center">
                                <div>
                                    <strong>${item.sku}</strong> - ${item.name}
                                    ${item.supplier ? `<small class="text-muted d-block">Supplier: ${item.supplier}</small>` : ''}
                                </div>
                                <div class="text-end">
                                    <div class="text-primary fw-bold">${formatCurrency(item.sale_price)}</div>
                                    <small class="text-muted">Stock: ${item.stock_qty}</small>
                                </div>
                            </div>
                        `;
                        div.addEventListener('click', () => selectItem(item));
                    } else if (url.includes('customers')) {
                        div.innerHTML = `
                            <div>
                                <strong>${item.name}</strong>
                                ${item.email ? `<div class="text-muted small">${item.email}</div>` : ''}
                                ${item.phone ? `<div class="text-muted small">${item.phone}</div>` : ''}
                            </div>
                        `;
                        div.addEventListener('click', () => selectCustomer(item));
                    }
                    
                    div.addEventListener('mouseenter', () => {
                        removeActive();
                        div.classList.add('active', 'bg-light');
                    });
                    
                    div.addEventListener('mouseleave', () => {
                        div.classList.remove('active', 'bg-light');
                    });
                    
                    resultsContainer.appendChild(div);
                });
                
                resultsContainer.style.display = 'block';
                currentFocus = -1;
            }

            function hideResults() {
                resultsContainer.style.display = 'none';
                currentFocus = -1;
            }

            function setActive(results) {
                removeActive();
                if (currentFocus >= results.length) currentFocus = 0;
                if (currentFocus < 0) currentFocus = results.length - 1;
                if (results[currentFocus]) {
                    results[currentFocus].classList.add('active', 'bg-light');
                }
            }

            function removeActive() {
                resultsContainer.querySelectorAll('.typeahead-item').forEach(item => {
                    item.classList.remove('active', 'bg-light');
                });
            }

            // Close results when clicking outside
            document.addEventListener('click', function(e) {
                if (!input.contains(e.target) && !resultsContainer.contains(e.target)) {
                    hideResults();
                }
            });
        });
    }

    // Cart functionality for sales
    function initCartFunctionality() {
        const cartTable = document.getElementById('dynamic-cart-table');
        const addItemInput = document.getElementById('add_item_input');
        const paymentMethodSelect = document.getElementById('payment_method');
        
        if (!cartTable) return;

        // Payment method change handler
        if (paymentMethodSelect) {
            paymentMethodSelect.addEventListener('change', function() {
                updatePaymentFields();
                computeTotals();
            });
        }

        // Add item from input
        if (addItemInput) {
            // Handle selection from typeahead
            window.selectItem = function(item) {
                // Prefer page-local addItemToCart if it exists (some templates implement their own cart logic)
                if (typeof window.addItemToCart === 'function') {
                    try {
                        window.addItemToCart(item.sku, item.name, 1, item.sale_price, item.tax_rate, item.stock_qty, item.supplier || '');
                    } catch (e) {
                        // fallback to app implementation
                        addRowFromItem(item);
                    }
                } else {
                    addRowFromItem(item);
                }
                addItemInput.value = '';
                hideTypeaheadResults(addItemInput);
            };
        }

        // Initialize existing rows
        const existingRows = cartTable.querySelectorAll('tbody tr');
        existingRows.forEach(row => {
            initCartRow(row);
        });

        // Initial calculation
        computeTotals();

        function addRowFromItem(item) {
            // Check if item already exists in cart
            const existingRow = cartTable.querySelector(`[name="sku_${item.sku}"]`);
            if (existingRow) {
                const qtyInput = cartTable.querySelector(`[name="qty_${item.sku}"]`);
                if (qtyInput) {
                    qtyInput.value = parseFloat(qtyInput.value || 0) + 1;
                    computeTotals();
                    showNotification(`Increased quantity for ${item.name}`, 'success');
                }
                return;
            }

            const tbody = cartTable.querySelector('tbody');
            const row = document.createElement('tr');
            // mark dynamic rows so other scripts (like clearCart) can find them
            row.classList.add('cart-item');
            row.innerHTML = `
                <td>
                    <input type="hidden" name="sku_${item.sku}" value="on">
                    <strong>${item.sku}</strong>
                </td>
                <td>
                    ${item.name}
                    <small class="text-muted d-block">${item.supplier || ''}</small>
                </td>
                <td class="line-price">${item.sale_price.toFixed(2)}</td>
                <td class="line-tax">${item.tax_rate.toFixed(2)}</td>
                <td style="width: 140px;">
              <input class="form-control line-qty" type="number" 
                  step="1" min="0" max="${item.stock_qty}" 
                  name="qty_${item.sku}" value="1">
                    <small class="text-muted">Available: ${item.stock_qty}</small>
                </td>
                <td>
                    <button type="button" class="btn btn-sm btn-danger btn-remove">
                        <i class="fas fa-trash"></i>
                    </button>
                </td>
            `;
            
            tbody.appendChild(row);
            initCartRow(row);
            computeTotals();
            showNotification(`Added ${item.name} to cart`, 'success');
        }

        function initCartRow(row) {
            const removeBtn = row.querySelector('.btn-remove');
            const qtyInput = row.querySelector('.line-qty');
            
            if (removeBtn) {
                removeBtn.addEventListener('click', function() {
                    row.remove();
                    computeTotals();
                    showNotification('Item removed from cart', 'info');
                });
            }
            
            if (qtyInput) {
                qtyInput.addEventListener('input', debounce(function() {
                    validateStockLimit(qtyInput);
                    computeTotals();
                }, 300));
            }
        }

        function validateStockLimit(qtyInput) {
            const max = parseFloat(qtyInput.getAttribute('max'));
            const value = parseFloat(qtyInput.value);
            
            if (value > max) {
                qtyInput.value = max;
                showNotification(`Maximum available quantity is ${max}`, 'warning');
            }
        }

        function computeTotals() {
            let subtotal = 0;
            let tax = 0;
            
            const rows = cartTable.querySelectorAll('tbody tr');
            rows.forEach(row => {
                const priceEl = row.querySelector('.line-price');
                const taxEl = row.querySelector('.line-tax');
                const qtyEl = row.querySelector('.line-qty');
                
                if (priceEl && taxEl && qtyEl) {
                    const price = parseFloat(priceEl.textContent) || 0;
                    const taxRate = parseFloat(taxEl.textContent) || 0;
                    const qty = parseFloat(qtyEl.value) || 0;
                    
                    const lineSubtotal = price * qty;
                    const lineTax = lineSubtotal * (taxRate / 100);
                    
                    subtotal += lineSubtotal;
                    tax += lineTax;
                }
            });
            
            const discount = parseFloat(document.getElementById('discount_input')?.value || 0);
            const total = subtotal + tax - discount;
            
            // Update display
            updateElement('cart_subtotal', subtotal.toFixed(2));
            updateElement('cart_tax', tax.toFixed(2));
            updateElement('cart_discount', discount.toFixed(2));
            updateElement('cart_total', total.toFixed(2));

            // Enable or disable checkout button based on whether there are rows
            const checkoutBtn = document.getElementById('checkout-btn');
            if (checkoutBtn) {
                checkoutBtn.disabled = rows.length === 0;
            }
            
            // Update paid amount for cash payments
            if (paymentMethodSelect && paymentMethodSelect.value === 'cash') {
                const paidInput = document.getElementById('paid_amount');
                if (paidInput && (!paidInput.value || parseFloat(paidInput.value) < total)) {
                    paidInput.value = total.toFixed(2);
                }
            }
        }

        function updatePaymentFields() {
            const method = paymentMethodSelect.value;
            
            document.querySelectorAll('.cash-only').forEach(el => {
                el.classList.toggle('d-none', method !== 'cash');
            });
            
            document.querySelectorAll('.online-only').forEach(el => {
                el.classList.toggle('d-none', method !== 'online');
            });
            
            document.querySelectorAll('.credit-only').forEach(el => {
                el.classList.toggle('d-none', method !== 'credit');
            });
        }

        function updateElement(id, value) {
            const element = document.getElementById(id);
            if (element) {
                element.textContent = value;
            }
        }

        // Customer selection
        window.selectCustomer = function(customer) {
            const customerInput = document.querySelector('[name="customer_name"]');
            if (customerInput) {
                customerInput.value = customer.name;
            }
            hideTypeaheadResults(document.querySelector('[data-typeahead*="customers"]'));
        };

        // Watch discount input
        const discountInput = document.getElementById('discount_input');
        if (discountInput) {
            discountInput.addEventListener('input', debounce(computeTotals, 300));
        }
    }

    // Item management functionality
    function initItemManagement() {
        // Bulk selection
        const selectAllCheckbox = document.getElementById('toggle_all');
        const itemCheckboxes = document.querySelectorAll('.item-checkbox');
        const deleteButton = document.getElementById('delete_selected');
        const selectButton = document.getElementById('select_items');
        
        if (selectAllCheckbox) {
            selectAllCheckbox.addEventListener('change', function() {
                itemCheckboxes.forEach(checkbox => {
                    checkbox.checked = this.checked;
                });
                updateDeleteButtonState();
            });
        }
        
        if (selectButton) {
            selectButton.addEventListener('click', function() {
                const allChecked = Array.from(itemCheckboxes).every(cb => cb.checked);
                itemCheckboxes.forEach(checkbox => {
                    checkbox.checked = !allChecked;
                });
                if (selectAllCheckbox) {
                    selectAllCheckbox.checked = !allChecked;
                }
                updateDeleteButtonState();
            });
        }
        
        itemCheckboxes.forEach(checkbox => {
            checkbox.addEventListener('change', updateDeleteButtonState);
        });
        
        if (deleteButton) {
            deleteButton.addEventListener('click', function() {
                const selected = Array.from(itemCheckboxes)
                    .filter(cb => cb.checked)
                    .map(cb => cb.value);
                
                if (selected.length === 0) {
                    showNotification('No items selected', 'warning');
                    return;
                }
                
                if (confirm(`Are you sure you want to delete ${selected.length} item(s)?`)) {
                    deleteItems(selected);
                }
            });
        }
        
        function updateDeleteButtonState() {
            const selectedCount = Array.from(itemCheckboxes).filter(cb => cb.checked).length;
            if (deleteButton) {
                deleteButton.disabled = selectedCount === 0;
                deleteButton.textContent = selectedCount > 0 ? `Delete (${selectedCount})` : 'Delete';
            }
        }
        
        function deleteItems(ids) {
            fetch('/inventory/items/delete', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ ids: ids })
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    showNotification(data.message, 'success');
                    setTimeout(() => location.reload(), 1000);
                } else {
                    showNotification(data.error || 'Delete failed', 'danger');
                }
            })
            .catch(error => {
                console.error('Delete error:', error);
                showNotification('Delete failed', 'danger');
            });
        }
    }

    // Form validation and enhancement
    function initFormValidation() {
        const forms = document.querySelectorAll('form[data-validate]');
        
        forms.forEach(form => {
            form.addEventListener('submit', function(e) {
                if (!validateForm(form)) {
                    e.preventDefault();
                    e.stopPropagation();
                }
                form.classList.add('was-validated');
            });
        });
        
        // Real-time validation
        document.querySelectorAll('input[required], select[required], textarea[required]').forEach(input => {
            input.addEventListener('blur', function() {
                validateField(this);
            });
            
            input.addEventListener('input', function() {
                if (this.classList.contains('is-invalid')) {
                    validateField(this);
                }
            });
        });
        
        function validateForm(form) {
            let isValid = true;
            const inputs = form.querySelectorAll('input, select, textarea');
            
            inputs.forEach(input => {
                if (!validateField(input)) {
                    isValid = false;
                }
            });
            
            return isValid;
        }
        
        function validateField(field) {
            let isValid = true;
            const value = field.value.trim();
            
            // Clear previous validation
            field.classList.remove('is-valid', 'is-invalid');
            
            // Required validation
            if (field.hasAttribute('required') && !value) {
                field.classList.add('is-invalid');
                isValid = false;
            }
            
            // Email validation
            if (field.type === 'email' && value) {
                const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
                if (!emailRegex.test(value)) {
                    field.classList.add('is-invalid');
                    isValid = false;
                }
            }
            
            // Number validation
            if (field.type === 'number' && value) {
                const num = parseFloat(value);
                const min = field.getAttribute('min');
                const max = field.getAttribute('max');
                
                if (isNaN(num) || (min && num < parseFloat(min)) || (max && num > parseFloat(max))) {
                    field.classList.add('is-invalid');
                    isValid = false;
                }
            }
            
            if (isValid && value) {
                field.classList.add('is-valid');
            }
            
            return isValid;
        }
    }

    // Initialize tooltips
    function initTooltips() {
        // Initialize Bootstrap tooltips if available
        if (typeof bootstrap !== 'undefined' && bootstrap.Tooltip) {
            document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(el => {
                new bootstrap.Tooltip(el);
            });
        }
    }

    // Theme toggle functionality
    function initThemeToggle() {
        const themeToggle = document.getElementById('theme-toggle');
        const body = document.body;
        
        // Get saved theme or default to light
        const savedTheme = localStorage.getItem('theme') || 'light';
        body.setAttribute('data-theme', savedTheme);
        
        if (themeToggle) {
            updateThemeIcon(savedTheme);
            
            themeToggle.addEventListener('click', function() {
                const currentTheme = body.getAttribute('data-theme');
                const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
                
                body.setAttribute('data-theme', newTheme);
                localStorage.setItem('theme', newTheme);
                updateThemeIcon(newTheme);
                
                // Update user preference via API if logged in
                updateUserTheme(newTheme);
            });
        }
        
        function updateThemeIcon(theme) {
            if (themeToggle) {
                themeToggle.innerHTML = theme === 'dark' ? 
                    '<i class="fas fa-sun"></i>' : 
                    '<i class="fas fa-moon"></i>';
            }
        }
        
        function updateUserTheme(theme) {
            fetch('/auth/set-theme', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded',
                },
                body: `theme=${theme}`
            }).catch(error => {
                console.error('Theme update error:', error);
            });
        }
    }

    // Mobile menu functionality
    function initMobileMenu() {
        const menuToggle = document.getElementById('mobile-menu-toggle');
        const sidebar = document.querySelector('.sidebar');
        
        if (menuToggle && sidebar) {
            menuToggle.addEventListener('click', function() {
                sidebar.classList.toggle('show');
            });
            
            // Close sidebar when clicking outside
            document.addEventListener('click', function(e) {
                if (!sidebar.contains(e.target) && !menuToggle.contains(e.target)) {
                    sidebar.classList.remove('show');
                }
            });
        }
    }

    // Initialize charts
    function initCharts() {
        if (typeof Chart !== 'undefined') {
            Chart.defaults.color = getComputedStyle(document.body).getPropertyValue('--text-primary');
            Chart.defaults.borderColor = getComputedStyle(document.body).getPropertyValue('--border-color');
        }
    }

    // Initialize DataTables
    function initDataTables() {
        if (typeof $ !== 'undefined' && $.fn.DataTable) {
            $('.data-table').DataTable({
                responsive: true,
                pageLength: 25,
                language: {
                    search: "Filter:",
                    lengthMenu: "Show _MENU_ entries per page",
                    info: "Showing _START_ to _END_ of _TOTAL_ entries",
                    paginate: {
                        first: "First",
                        last: "Last",
                        next: "Next",
                        previous: "Previous"
                    }
                }
            });
        }
    }

    // Real-time updates
    function initRealTimeUpdates() {
        // Update alert count
        updateAlertCount();
        
        // Refresh every 5 minutes
        setInterval(updateAlertCount, 5 * 60 * 1000);
    }
    
    function updateAlertCount() {
        fetch('/alerts/api/count')
            .then(response => response.json())
            .then(data => {
                updateAlertBadge(data.total, data.critical);
            })
            .catch(error => {
                console.error('Alert count update error:', error);
            });
    }
    
    function updateAlertBadge(total, critical) {
        const alertBadge = document.getElementById('alert-count');
        if (alertBadge) {
            if (total > 0) {
                alertBadge.textContent = total;
                alertBadge.className = critical > 0 ? 
                    'badge bg-danger' : 
                    'badge bg-warning';
                alertBadge.style.display = 'inline';
            } else {
                alertBadge.style.display = 'none';
            }
        }
    }

    // Utility function to hide typeahead results
    function hideTypeaheadResults(input) {
        if (input) {
            const results = input.nextElementSibling;
            if (results && results.classList.contains('typeahead-results')) {
                results.style.display = 'none';
            }
        }
    }

    // Export functions for global use
    window.ShopApp = {
        formatCurrency,
        showNotification,
        debounce
    };

})();

