"""End-to-end functional tests for MicroShop driven through Selenium WebDriver.

Each test exercises the frontend in a real Chrome browser; the frontend in turn
calls the product and order microservices, which persist to PostgreSQL.
"""
import uuid

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait


def _stock_of(driver, product_id):
    row = driver.find_element(By.CSS_SELECTOR, f"tr.product-row[data-id='{product_id}']")
    return int(row.find_element(By.CLASS_NAME, "product-stock").text)


def _place_order(driver, app_url, customer, product_id, quantity):
    driver.get(app_url + "/")
    driver.find_element(By.ID, "customer").send_keys(customer)
    Select(driver.find_element(By.ID, "product")).select_by_value(str(product_id))
    qty = driver.find_element(By.ID, "quantity")
    qty.clear()
    qty.send_keys(str(quantity))
    driver.find_element(By.ID, "place-order").click()


def test_home_page_lists_seeded_products(driver, app_url):
    driver.get(app_url + "/")
    assert "MicroShop" in driver.title
    rows = driver.find_elements(By.CSS_SELECTOR, "#products-table tr.product-row")
    assert len(rows) >= 5
    names = [r.find_element(By.CLASS_NAME, "product-name").text for r in rows]
    assert "Mechanical Keyboard" in names


def test_navigation_between_pages(driver, app_url):
    driver.get(app_url + "/")
    driver.find_element(By.ID, "nav-orders").click()
    assert driver.find_element(By.TAG_NAME, "h2").text == "Recent orders"
    driver.find_element(By.ID, "nav-add-product").click()
    assert driver.find_element(By.TAG_NAME, "h2").text == "Add a product"
    driver.find_element(By.ID, "nav-products").click()
    assert driver.find_element(By.TAG_NAME, "h2").text == "Product catalogue"


def test_place_order_workflow(driver, app_url):
    customer = f"Selenium User {uuid.uuid4().hex[:6]}"
    _place_order(driver, app_url, customer, product_id=2, quantity=2)
    WebDriverWait(driver, 10).until(EC.url_contains("/orders"))
    flash = driver.find_element(By.ID, "flash-success").text
    assert "placed: 2 x Wireless Mouse" in flash
    customers = [c.text for c in driver.find_elements(By.CLASS_NAME, "order-customer")]
    assert customer in customers


def test_order_reduces_stock_across_services(driver, app_url):
    driver.get(app_url + "/")
    before = _stock_of(driver, 1)
    _place_order(driver, app_url, "Stock Checker", product_id=1, quantity=3)
    WebDriverWait(driver, 10).until(EC.url_contains("/orders"))
    driver.get(app_url + "/")
    assert _stock_of(driver, 1) == before - 3


def test_order_rejected_when_stock_insufficient(driver, app_url):
    _place_order(driver, app_url, "Greedy Buyer", product_id=3, quantity=100000)
    error = WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.ID, "flash-error")))
    assert "insufficient stock" in error.text


def test_add_product_workflow(driver, app_url):
    name = f"Selenium Webcam {uuid.uuid4().hex[:6]}"
    driver.get(app_url + "/products/new")
    driver.find_element(By.ID, "name").send_keys(name)
    driver.find_element(By.ID, "price").send_keys("59.99")
    stock = driver.find_element(By.ID, "stock")
    stock.clear()
    stock.send_keys("15")
    driver.find_element(By.ID, "save-product").click()
    assert f"Product '{name}' added" in driver.find_element(By.ID, "flash-success").text
    names = [n.text for n in driver.find_elements(By.CLASS_NAME, "product-name")]
    assert name in names


def test_add_product_validation_error(driver, app_url):
    driver.get(app_url + "/products/new")
    driver.find_element(By.ID, "name").send_keys("No Price Item")
    driver.find_element(By.ID, "save-product").click()
    assert "Could not add product" in driver.find_element(By.ID, "flash-error").text


def test_footer_shows_version_and_pod(driver, app_url):
    driver.get(app_url + "/")
    assert driver.find_element(By.ID, "app-version").text != ""
    assert driver.find_element(By.ID, "pod-name").text != ""


def test_promo_banner_mentions_v3(driver, app_url):
    """DELIBERATELY FAILING check (failure-handling demo, reverted in the next commit)."""
    driver.get(app_url + "/")
    banner = driver.find_element(By.ID, "promo-banner").text
    assert "v3" in banner, f"unexpected promo banner text: {banner!r}"
