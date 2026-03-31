import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import api, { authAPI, knowledgeAPI } from '../services/api'

vi.mock('axios', () => {
  const mockAxiosInstance = {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
    interceptors: {
      request: { use: vi.fn() },
      response: { use: vi.fn() },
    },
  }
  return {
    default: {
      create: () => mockAxiosInstance,
      interceptors: {
        request: { use: vi.fn() },
        response: { use: vi.fn() },
      },
    },
  }
})

describe('API Service', () => {
  describe('authAPI', () => {
    it('should call login with correct credentials', async () => {
      const mockResponse = { data: { token: 'test-token', user: { id: '1' } } }
      vi.mocked(api.post).mockResolvedValue(mockResponse)

      const result = await authAPI.login('testuser', 'password123')

      expect(api.post).toHaveBeenCalledWith('/auth/login', {
        username: 'testuser',
        password: 'password123',
      })
      expect(result).toEqual(mockResponse)
    })

    it('should call register with user data', async () => {
      const mockResponse = { data: { id: '2', username: 'newuser' } }
      vi.mocked(api.post).mockResolvedValue(mockResponse)

      const result = await authAPI.register({
        username: 'newuser',
        email: 'new@test.com',
        password: 'password123',
      })

      expect(api.post).toHaveBeenCalledWith('/auth/register', {
        username: 'newuser',
        email: 'new@test.com',
        password: 'password123',
      })
      expect(result).toEqual(mockResponse)
    })

    it('should call logout', async () => {
      vi.mocked(api.post).mockResolvedValue({ data: { success: true } })

      await authAPI.logout()

      expect(api.post).toHaveBeenCalledWith('/auth/logout')
    })

    it('should call getCurrentUser', async () => {
      const mockUser = { data: { id: '1', username: 'testuser' } }
      vi.mocked(api.get).mockResolvedValue(mockUser)

      const result = await authAPI.getCurrentUser()

      expect(api.get).toHaveBeenCalledWith('/auth/me')
      expect(result).toEqual(mockUser)
    })

    it('should call changePassword', async () => {
      vi.mocked(api.post).mockResolvedValue({ data: { success: true } })

      await authAPI.changePassword('oldpass', 'newpass')

      expect(api.post).toHaveBeenCalledWith('/auth/change-password', {
        old_password: 'oldpass',
        new_password: 'newpass',
      })
    })
  })

  describe('knowledgeAPI', () => {
    it('should search with query', async () => {
      const mockResults = { data: [{ id: '1', title: 'Test' }] }
      vi.mocked(api.get).mockResolvedValue(mockResults)

      const result = await knowledgeAPI.search('test query', 10)

      expect(api.get).toHaveBeenCalledWith('/knowledge/search', {
        params: { query: 'test query', limit: 10 },
      })
      expect(result).toEqual(mockResults)
    })

    it('should get list with params', async () => {
      const mockList = { data: [], total: 0 }
      vi.mocked(api.get).mockResolvedValue(mockList)

      await knowledgeAPI.getList({ category: 'regulations', limit: 20 })

      expect(api.get).toHaveBeenCalledWith('/knowledge/list', {
        params: { category: 'regulations', limit: 20, offset: undefined },
      })
    })

    it('should get by id', async () => {
      const mockItem = { data: { id: 'abc-123', title: 'Test' } }
      vi.mocked(api.get).mockResolvedValue(mockItem)

      const result = await knowledgeAPI.getById('abc-123')

      expect(api.get).toHaveBeenCalledWith('/knowledge/abc-123')
      expect(result).toEqual(mockItem)
    })

    it('should create new knowledge entry', async () => {
      vi.mocked(api.post).mockResolvedValue({ data: { id: 'new-id' } })

      await knowledgeAPI.create({
        title: 'New Entry',
        content: 'Content here',
        category: 'regulations',
        tags: ['tag1', 'tag2'],
      })

      expect(api.post).toHaveBeenCalledWith('/knowledge', {
        title: 'New Entry',
        content: 'Content here',
        category: 'regulations',
        tags: ['tag1', 'tag2'],
      })
    })

    it('should delete by id', async () => {
      vi.mocked(api.delete).mockResolvedValue({ data: { success: true } })

      await knowledgeAPI.delete('abc-123')

      expect(api.delete).toHaveBeenCalledWith('/knowledge/abc-123')
    })
  })
})
