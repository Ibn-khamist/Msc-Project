document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('.nav-link').forEach(function (link) {
        link.addEventListener('click', function () {
            document.querySelectorAll('.nav-link').forEach(function (item) {
                item.classList.remove('active');
            });

            this.classList.add('active');
        });
    });
});