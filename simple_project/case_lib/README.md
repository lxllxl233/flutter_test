# 关键字库

`case_lib` 下的 Python 模块会被 DSL 插件递归导入并注册关键字。

## 分层

- `common/`：种子数据、内存假后端、测试上下文、通用关键字；
- `user/`：登录、查询用户；
- `product/`：商品、购物车；
- `trade/order/`：订单；
- `trade/payment/`：支付与退款。

关键字仍然是普通 Python 函数，通过 `@frame_keyword` 映射 DSL 名称和参数。

```python
@frame_keyword(name='登录', params={'用户名': 'username', '密码': 'password'})
def login(username, password):
    ...
```
