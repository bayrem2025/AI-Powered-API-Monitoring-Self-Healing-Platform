from locust import HttpUser, task, between


class GraphQLUser(HttpUser):
    wait_time = between(1, 3)

    @task
    def simple_query(self):
        query = """
        query RecentOrders($limit: Int){
            orders(limit: $limit) {
                id
                total
                status
                items { product_id quantity }
            }
        }
        """
        payload = {"query": query, "variables": {"limit": 5}}
        headers = {"Content-Type": "application/json"}
        self.client.post('/graphql', json=payload, headers=headers)
