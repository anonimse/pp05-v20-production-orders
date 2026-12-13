using MySqlConnector;
public static class Calculations
{
    public static decimal OrderTotal(MySqlConnection c,int orderId)
    {
        using var cmd=Database.Cmd(c,"""
            SELECT COALESCE(SUM(l.quantity*(COALESCE(m.cost,0)+COALESCE(o.cost,0))),0)
            FROM orders h
            LEFT JOIN order_lines l ON l.order_id=h.id
            LEFT JOIN (SELECT n.product_id,SUM(n.norm*m.price) cost
                FROM material_norms n JOIN materials m ON m.id=n.material_id GROUP BY n.product_id) m ON m.product_id=l.product_id
            LEFT JOIN (SELECT n.product_id,SUM(n.hours*o.rate_hour) cost
                FROM operation_norms n JOIN operations o ON o.id=n.operation_id GROUP BY n.product_id) o ON o.product_id=l.product_id
            WHERE h.id=@id GROUP BY h.id
            """,("@id",orderId));
        var value=cmd.ExecuteScalar();
        if(value is null)throw new ArgumentException("Заказ не найден.");
        return Math.Round(Convert.ToDecimal(value),2,MidpointRounding.AwayFromZero);
    }
}
