// Common helper function for visual Toast notifications
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) {
        // Create container if it doesn't exist
        const newContainer = document.createElement('div');
        newContainer.id = 'toast-container';
        newContainer.className = 'toast-container';
        document.body.appendChild(newContainer);
    }
    
    const toastContainer = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    
    let icon = 'ℹ️';
    if (type === 'success') icon = '✅';
    if (type === 'error') icon = '❌';
    if (type === 'warning') icon = '⚠️';
    
    toast.innerHTML = `
        <div style="font-size: 1.25rem;">${icon}</div>
        <div style="font-size: 0.9rem; font-weight: 500;">${message}</div>
    `;
    
    toastContainer.appendChild(toast);
    
    // Trigger CSS slide-in
    setTimeout(() => {
        toast.classList.add('show');
    }, 50);
    
    // Slide out and remove
    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => {
            toast.remove();
        }, 300);
    }, 4500);
}

// Global mobile sidebar control and helper utilities
document.addEventListener('DOMContentLoaded', () => {
    const sidebar = document.querySelector('.sidebar');
    const toggle = document.querySelector('.mobile-nav-toggle');
    
    if (toggle && sidebar) {
        toggle.addEventListener('click', (e) => {
            e.stopPropagation();
            sidebar.classList.toggle('active');
        });
        
        // Close sidebar if clicking outside of it on mobile
        document.addEventListener('click', (e) => {
            if (sidebar.classList.contains('active') && !sidebar.contains(e.target) && e.target !== toggle) {
                sidebar.classList.remove('active');
            }
        });
    }
    
    // Initialize alerts mark-as-read click listeners if in layout
    const markAllReadBtn = document.getElementById('mark-all-read');
    if (markAllReadBtn) {
        markAllReadBtn.addEventListener('click', () => {
            fetch('/alerts/read', { method: 'POST' })
                .then(res => res.json())
                .then(data => {
                    if (data.status === 'success') {
                        showToast('All alerts marked as read', 'success');
                        setTimeout(() => location.reload(), 1000);
                    }
                })
                .catch(() => showToast('Failed to mark alerts as read', 'error'));
        });
    }
    
    const alertItems = document.querySelectorAll('.alert-item.unread');
    alertItems.forEach(item => {
        item.addEventListener('click', () => {
            const alertId = item.dataset.alertId;
            if (alertId) {
                const formData = new FormData();
                formData.append('id', alertId);
                fetch('/alerts/read', {
                    method: 'POST',
                    body: formData
                })
                .then(res => res.json())
                .then(data => {
                    if (data.status === 'success') {
                        item.classList.remove('unread');
                        // Decrease global badge counts if exists
                        const badge = document.querySelector('.notification-badge');
                        if (badge) {
                            let val = parseInt(badge.textContent || 0) - 1;
                            if (val > 0) badge.textContent = val;
                            else badge.remove();
                        }
                    }
                });
            }
        });
    });
});
