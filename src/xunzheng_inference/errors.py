"""稳定的应用错误；消息中不得包含外部输入内容。"""


class IntegrationError(Exception):
    """使用安全、稳定的错误码表示接入失败。"""

    def __init__(self, code: str) -> None:
        """原样保留错误码，供日志和边界响应使用。"""
        super().__init__(code)
        self.code = code
