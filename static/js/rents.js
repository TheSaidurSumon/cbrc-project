document.addEventListener('DOMContentLoaded', function() {
    const amountInput = document.getElementById('amount');
    const discountInput = document.getElementById('discount');
    const totalPayInput = document.getElementById('total_pay');

    function calculateTotal() {
        const amount = parseFloat(amountInput.value) || 0;
        const discount = parseFloat(discountInput.value) || 0;
        const totalPay = amount - discount;
        totalPayInput.value = totalPay.toFixed(2);
    }

    if (amountInput && discountInput && totalPayInput) {
        amountInput.addEventListener('input', calculateTotal);
        discountInput.addEventListener('input', calculateTotal);
        calculateTotal(); // Initial calculation
    }
});
