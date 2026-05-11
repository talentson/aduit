#!/usr/bin/env python3
"""
AI助手接口测试脚本
"""
import requests
import json
import time
import os

BASE_URL = "http://localhost:8080"

class AITest:
    def __init__(self):
        self.access_token = None
        self.session_id = None
        
        # 创建测试用户并获取token
        self.setup_test_user()
    
    def setup_test_user(self):
        """创建测试用户并获取token"""
        print("设置测试用户...")
        
        timestamp = int(time.time())
        test_user = f"aitestuser_{timestamp}"
        test_email = f"{test_user}@test.com"
        test_pass = "TestPassword123!"
        
        # 注册用户
        register_url = f"{BASE_URL}/api/v1/auth/register"
        register_data = {
            "username": test_user,
            "email": test_email,
            "password": test_pass
        }
        
        try:
            resp = requests.post(register_url, json=register_data, timeout=10)
            if resp.status_code != 200:
                print(f"用户注册失败: {resp.status_code}")
                # 尝试登录现有用户
                test_user = "testuser_quick"
                test_pass = "TestPassword123!"
        except:
            # 使用现有测试用户
            test_user = "testuser_quick"
            test_pass = "TestPassword123!"
        
        # 登录获取token
        login_url = f"{BASE_URL}/api/v1/auth/login"
        login_data = {
            "username": test_user,
            "password": test_pass
        }
        
        try:
            resp = requests.post(login_url, json=login_data, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                self.access_token = data.get("access_token")
                print(f"获取到token: {self.access_token[:30]}...")
            else:
                print(f"登录失败: {resp.status_code}")
        except Exception as e:
            print(f"登录异常: {str(e)}")
    
    def get_headers(self):
        """获取认证headers"""
        if self.access_token:
            return {"Authorization": f"Bearer {self.access_token}"}
        return {}
    
    def test_ai_analyze(self):
        """测试AI智能分析接口"""
        print("\n=== 3.1 AI智能分析接口测试 ===")
        
        if not self.access_token:
            print("[SKIP] 无有效token，跳过测试")
            return False
        
        url = f"{BASE_URL}/api/ai/analyze"
        print(f"请求URL: {url}")
        
        # 准备测试数据
        test_files = []
        
        # 检查是否有测试文件可用
        test_doc_path = os.path.join(os.path.dirname(__file__), "测试文档.txt")
        if os.path.exists(test_doc_path):
            test_files = [("files", open(test_doc_path, "rb"))]
        else:
            # 如果没有测试文件，创建一个简单的文本文件
            test_content = """
            测试审计文档内容：
            1. 2026年第一季度财务报表显示收入为1000万元
            2. 发现异常支出项目：会议费200万元，占收入20%
            3. 建议：进一步核实会议费支出的合理性
            """
            with open(test_doc_path, "w", encoding="utf-8") as f:
                f.write(test_content)
            test_files = [("files", open(test_doc_path, "rb"))]
        
        # 准备表单数据
        data = {
            "project_name": "测试审计项目",
            "audit_target": "测试公司",
            "audit_period": "2026年第一季度",
            "audit_type": "general"
        }
        
        try:
            # 构建multipart/form-data请求
            files = test_files
            headers = self.get_headers()
            
            print(f"请求数据: {data}")
            print(f"文件: {len(files)}个")
            
            response = requests.post(url, data=data, files=files, headers=headers, timeout=30)
            print(f"状态码: {response.status_code}")
            
            # 关闭文件
            for _, file_obj in test_files:
                file_obj.close()
            
            if response.status_code == 200:
                data = response.json()
                print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
                
                if data.get("success") == True:
                    print("[PASS] AI智能分析接口测试通过")
                    return True
                else:
                    print(f"[FAIL] AI分析失败: {data.get('error', '未知错误')}")
                    return False
            elif response.status_code == 422:
                print(f"[INFO] 参数验证失败: {response.text}")
                # 尝试其他可能的接口路径
                return self.test_alternative_ai_paths()
            else:
                print(f"[FAIL] AI智能分析失败，状态码: {response.status_code}")
                print(f"响应内容: {response.text[:500]}")
                return False
                
        except requests.exceptions.ConnectionError:
            print("[FAIL] 无法连接到服务器")
            return False
        except Exception as e:
            print(f"[FAIL] 发生未知错误: {str(e)}")
            return False
    
    def test_alternative_ai_paths(self):
        """测试其他可能的AI接口路径"""
        print("\n尝试其他AI接口路径...")
        
        alternative_paths = [
            "/api/v1/ai/analyze",
            "/ai/analyze",
            "/v1/ai/analyze"
        ]
        
        test_doc_path = os.path.join(os.path.dirname(__file__), "测试文档.txt")
        if not os.path.exists(test_doc_path):
            return False
        
        headers = self.get_headers()
        
        for path in alternative_paths:
            url = f"{BASE_URL}{path}"
            print(f"\n测试路径: {url}")
            
            data = {
                "project_name": "测试审计项目",
                "audit_target": "测试公司",
                "audit_period": "2026年第一季度",
                "audit_type": "general"
            }
            
            try:
                with open(test_doc_path, "rb") as f:
                    files = [("files", f)]
                    response = requests.post(url, data=data, files=files, headers=headers, timeout=10)
                    print(f"状态码: {response.status_code}")
                    
                    if response.status_code == 200:
                        data = response.json()
                        print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
                        print(f"[PASS] 找到正确的AI接口路径: {path}")
                        return True
            except:
                continue
        
        print("[FAIL] 未找到正确的AI接口路径")
        return False
    
    def test_chat_create_session(self):
        """测试创建对话会话接口"""
        print("\n=== 3.2 创建对话会话接口测试 ===")
        
        if not self.access_token:
            print("[SKIP] 无有效token，跳过测试")
            return False
        
        url = f"{BASE_URL}/api/ai/chat/create-session"
        print(f"请求URL: {url}")
        
        data = {
            "project_name": "测试审计项目",
            "audit_target": "测试公司",
            "audit_period": "2026年第一季度"
        }
        
        print(f"请求数据: {json.dumps(data, ensure_ascii=False)}")
        
        try:
            headers = self.get_headers()
            response = requests.post(url, json=data, headers=headers, timeout=10)
            print(f"状态码: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
                
                # 提取session_id
                session_data = data.get("data", {})
                self.session_id = session_data.get("session_id")
                
                if self.session_id:
                    print(f"[PASS] 创建对话会话成功，session_id: {self.session_id}")
                    return True
                else:
                    print("[FAIL] 未返回session_id")
                    return False
            elif response.status_code == 422:
                print(f"[INFO] 参数验证失败: {response.text}")
                # 尝试其他路径
                return self.test_alternative_chat_paths()
            else:
                print(f"[FAIL] 创建对话会话失败，状态码: {response.status_code}")
                print(f"响应内容: {response.text[:500]}")
                return False
                
        except requests.exceptions.ConnectionError:
            print("[FAIL] 无法连接到服务器")
            return False
        except Exception as e:
            print(f"[FAIL] 发生未知错误: {str(e)}")
            return False
    
    def test_alternative_chat_paths(self):
        """测试其他可能的聊天接口路径"""
        print("\n尝试其他聊天接口路径...")
        
        alternative_paths = [
            "/api/v1/ai/chat/create-session",
            "/ai/chat/create-session",
            "/v1/ai/chat/create-session"
        ]
        
        data = {
            "project_name": "测试审计项目",
            "audit_target": "测试公司",
            "audit_period": "2026年第一季度"
        }
        
        headers = self.get_headers()
        
        for path in alternative_paths:
            url = f"{BASE_URL}{path}"
            print(f"\n测试路径: {url}")
            
            try:
                response = requests.post(url, json=data, headers=headers, timeout=10)
                print(f"状态码: {response.status_code}")
                
                if response.status_code == 200:
                    resp_data = response.json()
                    print(f"响应数据: {json.dumps(resp_data, ensure_ascii=False, indent=2)}")
                    
                    session_data = resp_data.get("data", {})
                    self.session_id = session_data.get("session_id")
                    
                    if self.session_id:
                        print(f"[PASS] 找到正确的聊天接口路径: {path}")
                        return True
            except:
                continue
        
        print("[FAIL] 未找到正确的聊天接口路径")
        return False
    
    def test_chat_send_message(self):
        """测试发送对话消息接口"""
        print("\n=== 3.3 发送对话消息接口测试 ===")
        
        if not self.access_token:
            print("[SKIP] 无有效token，跳过测试")
            return False
        
        if not self.session_id:
            print("[SKIP] 无session_id，跳过测试")
            return False
        
        url = f"{BASE_URL}/api/ai/chat/message"
        print(f"请求URL: {url}")
        
        data = {
            "session_id": self.session_id,
            "message": "请帮我分析这个审计项目中的主要风险点"
        }
        
        print(f"请求数据: {json.dumps(data, ensure_ascii=False)}")
        
        try:
            headers = self.get_headers()
            response = requests.post(url, json=data, headers=headers, timeout=10)
            print(f"状态码: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                print(f"响应数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
                print("[PASS] 发送对话消息成功")
                return True
            elif response.status_code == 422:
                print(f"[INFO] 参数验证失败: {response.text}")
                # 尝试其他路径
                return self.test_alternative_message_paths()
            else:
                print(f"[FAIL] 发送对话消息失败，状态码: {response.status_code}")
                print(f"响应内容: {response.text[:500]}")
                return False
                
        except requests.exceptions.ConnectionError:
            print("[FAIL] 无法连接到服务器")
            return False
        except Exception as e:
            print(f"[FAIL] 发生未知错误: {str(e)}")
            return False
    
    def test_alternative_message_paths(self):
        """测试其他可能的发送消息接口路径"""
        print("\n尝试其他发送消息接口路径...")
        
        if not self.session_id:
            return False
        
        alternative_paths = [
            "/api/v1/ai/chat/message",
            "/ai/chat/message",
            "/v1/ai/chat/message"
        ]
        
        data = {
            "session_id": self.session_id,
            "message": "请帮我分析这个审计项目中的主要风险点"
        }
        
        headers = self.get_headers()
        
        for path in alternative_paths:
            url = f"{BASE_URL}{path}"
            print(f"\n测试路径: {url}")
            
            try:
                response = requests.post(url, json=data, headers=headers, timeout=10)
                print(f"状态码: {response.status_code}")
                
                if response.status_code == 200:
                    resp_data = response.json()
                    print(f"响应数据: {json.dumps(resp_data, ensure_ascii=False, indent=2)}")
                    print(f"[PASS] 找到正确的消息接口路径: {path}")
                    return True
            except:
                continue
        
        print("[FAIL] 未找到正确的消息接口路径")
        return False

def main():
    """主测试函数"""
    print("=" * 60)
    print("审计系统 - AI助手接口测试")
    print("=" * 60)
    
    tester = AITest()
    test_results = []
    
    # 执行所有AI助手接口测试
    test_results.append(("AI智能分析接口", tester.test_ai_analyze()))
    test_results.append(("创建对话会话接口", tester.test_chat_create_session()))
    test_results.append(("发送对话消息接口", tester.test_chat_send_message()))
    
    # 打印测试总结
    print("\n" + "=" * 60)
    print("测试总结")
    print("=" * 60)
    
    passed = 0
    failed = 0
    
    for test_name, result in test_results:
        if result:
            passed += 1
            print(f"[PASS] {test_name}: 通过")
        else:
            failed += 1
            print(f"[FAIL] {test_name}: 失败")
    
    print(f"\n总计: {passed}个通过, {failed}个失败")
    
    if failed > 0:
        print("[FAIL] AI助手接口测试失败")
        return 1
    else:
        print("[PASS] AI助手接口测试全部通过")
        return 0

if __name__ == "__main__":
    import sys
    sys.exit(main())