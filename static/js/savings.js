// Savings and Financial Tracker animation effects
document.addEventListener('DOMContentLoaded', () => {
    // Progress bar fill trigger
    const progressFill = document.querySelector('.savings-progress-fill');
    if (progressFill) {
        const targetWidth = progressFill.dataset.targetWidth || '0';
        setTimeout(() => {
            progressFill.style.width = `${targetWidth}%`;
        }, 150);
    }
    
    // Count-up animation for financial metrics
    const counters = document.querySelectorAll('.animate-counter');
    counters.forEach(counter => {
        const target = parseFloat(counter.dataset.targetValue || 0);
        const prefix = counter.dataset.prefix || '';
        const suffix = counter.dataset.suffix || '';
        const decimals = parseInt(counter.dataset.decimals || 0);
        
        let start = 0;
        const duration = 1000; // 1 second animation duration
        const startTime = performance.now();
        
        function updateCounter(currentTime) {
            const elapsedTime = currentTime - startTime;
            if (elapsedTime >= duration) {
                counter.textContent = prefix + target.toFixed(decimals) + suffix;
            } else {
                const progress = elapsedTime / duration;
                // Easing curve (easeOutQuad)
                const easedProgress = progress * (2 - progress);
                const currentVal = start + (target - start) * easedProgress;
                counter.textContent = prefix + currentVal.toFixed(decimals) + suffix;
                requestAnimationFrame(updateCounter);
            }
        }
        
        if (target > 0) {
            requestAnimationFrame(updateCounter);
        } else {
            counter.textContent = prefix + (0).toFixed(decimals) + suffix;
        }
    });
});
