INSERT INTO orders (
    id, customer_name, product_name, amount_inr,
    status, payment_status, delivered_at, refundable
)
VALUES
    ('ORD-1001', 'Demo Customer A', 'Wireless Headphones',
     2499.00, 'delivered', 'paid', NOW() - INTERVAL '2 days', TRUE),

    ('ORD-1002', 'Demo Customer B', 'Mechanical Keyboard',
     3999.00, 'delivered', 'paid', NOW() - INTERVAL '45 days', FALSE),

    ('ORD-1003', 'Demo Customer C', 'USB-C Hub',
     1499.00, 'processing', 'paid', NULL, TRUE),

    ('ORD-1004', 'Demo Customer D', 'Portable SSD',
     5999.00, 'delivered', 'paid', NOW() - INTERVAL '3 days', TRUE),

    ('ORD-1005', 'Demo Customer E', 'Laptop Stand',
     1299.00, 'cancelled', 'refunded', NULL, FALSE)

ON CONFLICT (id) DO NOTHING;

INSERT INTO refunds (order_id, amount_inr, reason, status)
VALUES
    ('ORD-1005', 1299.00, 'Order cancelled', 'completed')
ON CONFLICT (order_id) DO NOTHING;